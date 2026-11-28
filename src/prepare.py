"""Raw pings -> merged stays, global 500 m cells and dataset-level aggregates.

Presence rule: every ping covers its own 30-min bin. Consecutive bins in the
same cell merge into one stay. A stay is never stretched to the next ping.
"""

from __future__ import annotations

import os

import polars as pl

import common as C


def load_pings() -> pl.DataFrame:
    path = os.environ.get("YJMOB_PATH")
    if not path:
        raise SystemExit("set YJMOB_PATH to yjmob_wgs84_simple.parquet")
    lf = pl.scan_parquet(path).select("uid", "d", "t", "lat", "lon", "timestamp")
    if C.MAX_USERS:
        lf = lf.filter(pl.col("uid") < C.MAX_USERS)
    df = lf.collect()
    # The method relies on: aligned bins, timestamp == d/t, one ping per user-bin.
    expected = pl.lit(C.EPOCH).str.to_datetime(time_unit="us") + pl.duration(
        minutes=(pl.col("d") * C.BINS_PER_DAY + pl.col("t")) * C.BIN_MIN, time_unit="us"
    )
    assert df.select((pl.col("timestamp") == expected).all()).item(), "timestamp does not match (d, t)"
    return df.drop("timestamp")


def main() -> None:
    C.ensure_dirs()
    with C.Stage("load"):
        pings = load_pings()

    with C.Stage("cells"):
        cells = pings.select("lat", "lon").unique().sort("lat", "lon").with_row_index("location_id")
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
        new_stay = (
            (pl.col("uid") != pl.col("uid").shift())
            | (pl.col("location_id") != pl.col("location_id").shift())
            | (pl.col("bin") != pl.col("bin").shift() + 1)
        ).fill_null(True)
        origin = pl.lit(C.EPOCH).str.to_datetime(time_unit="us")
        to_time = lambda e: origin + pl.duration(minutes=e.cast(pl.Int64) * C.BIN_MIN, time_unit="us")
        stays = (
            pings.with_columns(new_stay.cum_sum().alias("stay"))
            .group_by("stay", maintain_order=True)
            .agg(
                pl.col("uid").first(),
                pl.col("location_id").first(),
                pl.col("bin").first().alias("first_bin"),
                pl.len().alias("n_bins"),
            )
            .with_columns(
                to_time(pl.col("first_bin")).alias("started_at"),
                to_time(pl.col("first_bin") + pl.col("n_bins")).alias("finished_at"),
            )
            .drop("stay")
        )
        assert stays["n_bins"].sum() == pings.height
        stays.write_parquet(C.WORK / "stays.parquet")

    with C.Stage("dataset aggregates"):
        n_users = pings["uid"].n_unique()
        # Map density per cell. Cells seen by fewer than MIN_CELL_USERS users are withheld.
        density = (
            pings.group_by("location_id")
            .agg(pl.len().alias("pings"), pl.col("uid").n_unique().alias("users"))
            .join(cells, on="location_id")
        )
        published = density.filter(pl.col("users") >= C.MIN_CELL_USERS).sort("lat", "lon")
        C.write_csv(published.select("lat", "lon", "pings", "users"), "dataset_cells.csv")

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
            .agg(pl.len().alias("pings"))
            .sort("t")
            .with_columns((pl.col("t") * 0.5).alias("hour"))
        )
        C.write_csv(by_slot, "dataset_by_slot.csv")

        # Observed bins per user-day: how sparse the data is.
        per_user_day = pings.group_by("uid", pl.col("bin") // C.BINS_PER_DAY).agg(pl.len().alias("bins"))
        C.write_csv(
            per_user_day.group_by("bins").agg(pl.len().alias("user_days")).sort("bins"),
            "dataset_bins_per_user_day.csv",
        )
        dm7 = daily.group_by("d_mod_7").agg(pl.col("working_day").sum().alias("working_days"), pl.len()).sort("d_mod_7")
        C.update_numbers(
            "dataset",
            {
                "pings": pings.height,
                "users": n_users,
                "days": int(daily.height),
                "bin_minutes": C.BIN_MIN,
                "cells_occupied": cells.height,
                "cells_published_min_users": published.height,
                "stays_after_merging": stays.height,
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
