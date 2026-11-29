"""Raw pings -> stays, global 500 m cells and dataset-level aggregates.

Presence is defined by stays (src/staydef.py): successive pings in one cell with
gaps of at most one hour, within a day, at least two pings. Dataset-level tables
(map, days, slots) and home/work identification use all observed pings.
"""

from __future__ import annotations

import os

import polars as pl

import common as C
from grid import grid_indices
from staydef import MAX_MISSING_BINS, MIN_PINGS, stay_bins, stay_table


def load_pings() -> tuple[pl.DataFrame, int]:
    path = os.environ.get("YJMOB_PATH")
    if not path:
        raise SystemExit("set YJMOB_PATH to yjmob_wgs84_simple.parquet")
    lf = pl.scan_parquet(path).select("uid", "d", "t", "lat", "lon", "timestamp")
    if C.MAX_USERS:
        lf = lf.filter(pl.col("uid") < C.MAX_USERS)
    df = lf.collect()
    # The method relies on aligned bins: timestamp == constant origin + (d, t).
    offset = df.select(
        pl.col("timestamp") - pl.duration(minutes=(pl.col("d") * C.BINS_PER_DAY + pl.col("t")) * C.BIN_MIN)
    ).to_series()
    assert offset.n_unique() == 1, "timestamp does not match (d, t)"
    total = df.height
    df = df.drop("timestamp").filter(~pl.col("d").is_in(list(C.EXCLUDED_DAYS)))
    return df, total - df.height


def merge_stays(bins: pl.DataFrame, compact: bool = True) -> pl.DataFrame:
    """Consecutive bins in the same cell become one interval. ``bins`` is sorted by (uid, bin).

    With ``compact``, times skip the excluded days (later days move back), so that
    RECAST's time steps are exactly the days analysed, with no empty day in
    persistence.
    """
    new_stay = (
        (pl.col("uid") != pl.col("uid").shift())
        | (pl.col("location_id") != pl.col("location_id").shift())
        | (pl.col("bin") != pl.col("bin").shift() + 1)
    ).fill_null(True)
    origin = pl.lit(C.EPOCH).str.to_datetime(time_unit="us")
    to_time = lambda e: origin + pl.duration(minutes=e.cast(pl.Int64) * C.BIN_MIN, time_unit="us")
    skipped = sum(
        (pl.col("first_bin") // C.BINS_PER_DAY > day).cast(pl.Int64) * C.BINS_PER_DAY for day in (C.EXCLUDED_DAYS if compact else ())
    )
    stays = (
        bins.with_columns(new_stay.cum_sum().alias("stay"))
        .group_by("stay", maintain_order=True)
        .agg(
            pl.col("uid").first(),
            pl.col("location_id").first(),
            pl.col("bin").first().alias("first_bin"),
            pl.len().alias("n_bins"),
        )
        .with_columns((pl.col("first_bin").cast(pl.Int64) - skipped).alias("compact_bin"))
        .with_columns(
            to_time(pl.col("compact_bin")).alias("started_at"),
            to_time(pl.col("compact_bin") + pl.col("n_bins")).alias("finished_at"),
        )
        .drop("stay")
    )
    assert stays["n_bins"].sum() == bins.height
    return stays


def main() -> None:
    C.ensure_dirs()
    with C.Stage("load"):
        pings, excluded_pings = load_pings()

    with C.Stage("cells"):
        cells = pings.select("lat", "lon").unique().sort("lat", "lon")
        x, y = grid_indices(cells["lat"].to_numpy(), cells["lon"].to_numpy())
        # ids follow the grid indices, so no result depends on the coordinates themselves
        cells = cells.with_columns(x=pl.Series(x), y=pl.Series(y)).sort("x", "y").with_row_index("location_id")
        pings = pings.join(cells, on=["lat", "lon"]).select(
            pl.col("uid").cast(pl.UInt32),
            "location_id",
            (pl.col("d") * C.BINS_PER_DAY + pl.col("t")).cast(pl.UInt32).alias("bin"),
        )
        pings = pings.sort("uid", "bin")
        assert pings.select((~((pl.col("uid") == pl.col("uid").shift()) & (pl.col("bin") == pl.col("bin").shift()))).all()).item()
        pings.write_parquet(C.WORK / "pings.parquet")
        cells.write_parquet(C.WORK / "cells.parquet")

    with C.Stage("stays"):
        table = stay_table(pings)
        covered = stay_bins(table, pings)
        table.write_parquet(C.WORK / "stay_table.parquet")
        covered.write_parquet(C.WORK / "stay_bins.parquet")
        # RECAST input: the covered bins as intervals
        stays = merge_stays(covered)
        stays.write_parquet(C.WORK / "stays.parquet")

    with C.Stage("dataset aggregates"):
        n_users = pings["uid"].n_unique()
        # Map density per cell. Cells seen by fewer than MIN_CELL_USERS users are withheld.
        density = (
            pings.group_by("location_id")
            .agg(pl.len().alias("pings"), pl.col("uid").n_unique().alias("users"))
            .join(cells, on="location_id")
        )
        published = density.filter(pl.col("users") >= C.MIN_CELL_USERS).sort("x", "y")
        C.write_csv(published.select("x", "y", "lat", "lon", "pings", "users"), "dataset_cells.csv")

        daily = (
            pings.with_columns((pl.col("bin") // C.BINS_PER_DAY).alias("d"), (pl.col("bin") % C.BINS_PER_DAY).alias("t"))
            .group_by("d")
            .agg(
                pl.len().alias("pings"),
                pl.col("uid").n_unique().alias("users"),
                ((pl.col("t") >= 14) & (pl.col("t") < 18)).mean().alias("morning_share_07_09"),
            )
            .sort("d")
            .with_columns(
                (pl.col("morning_share_07_09") > C.WORKDAY_AM_SHARE).alias("working_day"),
                (pl.col("d") % 7).alias("d_mod_7"),
            )
        )
        C.write_csv(daily, "dataset_by_day.csv")
        daily.select("d", "working_day").write_parquet(C.WORK / "days.parquet")

        by_slot = (
            pings.group_by((pl.col("bin") % C.BINS_PER_DAY).alias("t"))
            .agg(pl.len().alias("pings"), pl.col("uid").n_unique().alias("users"))
            .sort("t")
            .with_columns((pl.col("t") * 0.5).alias("hour"))
        )
        C.write_csv(by_slot, "dataset_by_slot.csv")

        # Observed bins per user-day: how sparse the data is.
        per_user_day = pings.group_by("uid", pl.col("bin") // C.BINS_PER_DAY).agg(pl.len().alias("bins"))
        sparsity = per_user_day.group_by("bins").agg(pl.len().alias("user_days"), pl.col("uid").n_unique().alias("users")).sort("bins")
        rows = []
        for lo, hi in C.merge_bins(sparsity["users"].to_list(), C.MIN_CELL_USERS):
            part = per_user_day.filter(pl.col("bins").is_between(sparsity["bins"][lo], sparsity["bins"][hi]))
            rows.append({"bins_low": sparsity["bins"][lo], "bins_high": sparsity["bins"][hi],
                         "user_days": part.height, "users": part["uid"].n_unique()})
        C.write_csv(pl.DataFrame(rows), "dataset_bins_per_user_day.csv")
        dm7 = daily.group_by("d_mod_7").agg(pl.col("working_day").sum().alias("working_days"), pl.len()).sort("d_mod_7")
        C.update_numbers(
            "dataset",
            {
                "pings": pings.height,
                "users": n_users,
                "days": int(daily.height),
                "excluded_days": list(C.EXCLUDED_DAYS),
                "pings_excluded": excluded_pings,
                "bin_minutes": C.BIN_MIN,
                "cells_occupied": cells.height,
                "cells_published_min_users": published.height,
                "stay_definition": {"max_missing_half_hours": MAX_MISSING_BINS, "min_pings": MIN_PINGS, "within_one_day": True},
                "stays": table.height,
                "share_of_pings_in_stays": float(covered["observed"].sum() / pings.height),
                "share_of_observed_user_days_with_a_stay": covered.select("uid", pl.col("bin") // C.BINS_PER_DAY).unique().height / per_user_day.height,
                "stay_person_half_hours": covered.height,
                "filled_share_of_stay_time": float((~covered["observed"]).mean()),
                "users_without_any_stay": C.censor(n_users - table["uid"].n_unique()),
                "median_observed_bins_per_user_day": float(per_user_day["bins"].median()),
                "observed_user_days": per_user_day.height,
                "working_days_data_driven": int(daily["working_day"].sum()),
                "non_working_days_data_driven": int((~daily["working_day"]).sum()),
                "working_days_by_d_mod_7": dict(zip(map(str, dm7["d_mod_7"].to_list()), dm7["working_days"].to_list())),
                "morning_share_gap": [
                    float(daily.filter(~pl.col("working_day"))["morning_share_07_09"].max()),
                    float(daily.filter(pl.col("working_day"))["morning_share_07_09"].min()),
                ],
            },
        )


if __name__ == "__main__":
    main()
