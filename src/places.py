"""Home / work / other per (user, cell) with fastmob's Locations.identify.

Home and work use ALL observed pings, not only stay time: they describe where a
user is seen, not when contacts can be made.

"work" means the cell, other than home, with the most weekday 08:00-18:00
observations. It is not a verified workplace.

fastmob's rule (method="freq") gives a whole staypoint's duration to the hour
and weekday of its *start*. With merged stays, an overnight stay that starts at
18:00 earns no night time at all. Passing one staypoint per 30-min bin makes the
same library rule count each half hour where it belongs. The variant with unbroken runs of pings
is also computed and the disagreement reported.
"""

from __future__ import annotations

import gc

import polars as pl

import common as C
import fm

KEY = ["uid", "location_id"]
WEAK_SUPPORT_DAYS = 5


def labels(user_locations, staypoints) -> pl.DataFrame:
    return pl.DataFrame(user_locations.identify(staypoints).df).select(*KEY, "purpose")


def main() -> None:
    C.ensure_dirs()
    with C.Stage("user locations"):
        locations = fm.user_locations()
    with C.Stage("identify on 30-min staypoints"):
        bins = fm.bin_staypoints()
        places = labels(locations, bins).sort(KEY)
        del bins
        gc.collect()
    places.write_parquet(C.WORK / "places.parquet")
    with C.Stage("identify on merged stays (comparison only)"):
        merged = labels(locations, fm.consecutive_ping_staypoints())
        gc.collect()

    n_users = places["uid"].n_unique()
    pick = lambda df, name: df.filter(pl.col("purpose") == name).select("uid", "location_id")
    comparison = {}
    for name in ("home", "work"):
        j = pick(places, name).join(pick(merged, name), on="uid", how="full", coalesce=True, suffix="_merged")
        both = j.drop_nulls()
        comparison[name] = {
            "users_without_label_30min_input": C.censor(n_users - pick(places, name).height),
            "users_without_label_merged_input": C.censor(n_users - pick(merged, name).height),
            "share_same_cell_when_both": float((both["location_id"] == both["location_id_merged"]).mean()),
        }
    del merged

    with C.Stage("diagnostics"):
        pings = pl.read_parquet(C.WORK / "pings.parquet").join(places, on=KEY, how="left")
        days = pl.read_parquet(C.WORK / "days.parquet")
        pings = pings.with_columns(
            d=(pl.col("bin") // C.BINS_PER_DAY).cast(pl.Int64), t=pl.col("bin") % C.BINS_PER_DAY
        ).join(days, on="d", how="left")

        # How many days support each label (night for home, weekday 08-18 for work).
        night = (pl.col("t") >= 44) | (pl.col("t") < 12)
        weekday_daytime = (pl.col("d") % 7).is_between(1, 5) & (pl.col("t") >= 16) & (pl.col("t") < 36)
        support = []
        for name, window in (("home", night), ("work", weekday_daytime)):
            s = (
                pings.filter((pl.col("purpose") == name) & window)
                .group_by("uid")
                .agg(pl.col("d").n_unique().alias("support_days"))
            )
            support.append(s.with_columns(purpose=pl.lit(name)))
        support = pl.concat(support)
        rows = []
        for name in ("home", "work"):
            hist = support.filter(pl.col("purpose") == name).group_by("support_days").agg(pl.len().alias("users")).sort("support_days")
            for lo, hi in C.merge_bins(hist["users"].to_list(), C.MIN_CELL_USERS):
                rows.append({"purpose": name, "support_days_low": hist["support_days"][lo],
                             "support_days_high": hist["support_days"][hi], "users": int(hist["users"][lo : hi + 1].sum())})
        C.write_csv(pl.DataFrame(rows), "places_label_support.csv")
        weak = support.filter((pl.col("purpose") == "work") & (pl.col("support_days") < WEAK_SUPPORT_DAYS))["uid"]
        pl.DataFrame({"uid": weak}).sort("uid").write_parquet(C.WORK / "weak_work_users.parquet")

        C.write_csv(
            pings.group_by("working_day", "t", "purpose")
            .agg(pl.len().alias("pings"), pl.col("uid").n_unique().alias("users"))
            .sort("working_day", "t", "purpose")
            .with_columns(share=pl.col("pings") / pl.col("pings").sum().over("working_day", "t"))
            .filter(pl.col("users") >= C.MIN_CELL_USERS),
            "purpose_by_slot.csv",
        )
        share = pings.group_by("purpose").agg(pl.len().alias("n")).with_columns(pl.col("n") / pl.col("n").sum())

        # How noisy is "the same 500 m cell"? Night pings relative to the home cell, in grid steps.
        centres = pl.read_parquet(C.WORK / "cells.parquet").select("location_id", pl.col("x").cast(pl.Int32), pl.col("y").cast(pl.Int32))
        homes = pick(places, "home").join(centres, on="location_id").select("uid", home_x="x", home_y="y")
        steps = pl.max_horizontal((pl.col("x") - pl.col("home_x")).abs(), (pl.col("y") - pl.col("home_y")).abs())
        near = (
            pings.filter(night).select("uid", "location_id").join(centres, on="location_id").join(homes, on="uid")
            .select(same_cell=(steps == 0).mean(), within_one_cell=(steps <= 1).mean())
            .to_dicts()[0]
        )

    C.update_numbers(
        "places",
        {
            "users": n_users,
            "users_without_home": C.censor(n_users - pick(places, "home").height),
            "users_without_work": C.censor(n_users - pick(places, "work").height),
            "users_with_weak_work": C.censor(weak.len()),
            "weak_work_definition_days": WEAK_SUPPORT_DAYS,
            "median_support_days": {
                name: float(support.filter(pl.col("purpose") == name)["support_days"].median()) for name in ("home", "work")
            },
            "share_of_observed_time": dict(zip(share["purpose"].to_list(), share["n"].to_list())),
            "merged_stay_input_comparison": comparison,
            "night_pings_relative_to_home_cell": near,
        },
    )


if __name__ == "__main__":
    main()
