"""Home / work / other per (user, cell) with fastmob's Locations.identify.

fastmob's rule (method="freq") gives a whole staypoint's duration to the hour
and weekday of its *start*. With merged stays, an overnight stay that starts at
18:00 earns no night time at all. Passing one staypoint per 30-min bin makes the
same library rule count each half hour where it belongs. The merged-stay variant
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
        merged = labels(locations, fm.merged_staypoints())
        gc.collect()

    n_users = places["uid"].n_unique()
    pick = lambda df, name: df.filter(pl.col("purpose") == name).select("uid", "location_id")
    comparison = {}
    for name in ("home", "work"):
        j = pick(places, name).join(pick(merged, name), on="uid", how="full", coalesce=True, suffix="_merged")
        both = j.drop_nulls()
        comparison[name] = {
            "users_labelled_30min_input": pick(places, name).height,
            "users_labelled_merged_input": pick(merged, name).height,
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
        C.write_csv(
            support.group_by("purpose", "support_days").agg(pl.len().alias("users")).sort("purpose", "support_days"),
            "places_label_support.csv",
        )
        weak = support.filter((pl.col("purpose") == "work") & (pl.col("support_days") < WEAK_SUPPORT_DAYS))["uid"]
        pl.DataFrame({"uid": weak}).sort("uid").write_parquet(C.WORK / "weak_work_users.parquet")

        C.write_csv(
            pings.group_by("working_day", "t", "purpose")
            .agg(pl.len().alias("pings"))
            .sort("working_day", "t", "purpose")
            .with_columns(share=pl.col("pings") / pl.col("pings").sum().over("working_day", "t")),
            "purpose_by_slot.csv",
        )
        share = pings.group_by("purpose").agg(pl.len().alias("n")).with_columns(pl.col("n") / pl.col("n").sum())

        # How noisy is "the same 500 m cell"? Distance of night pings from the home cell.
        centres = pl.read_parquet(C.WORK / "cells.parquet")
        homes = pick(places, "home").join(centres, on="location_id").select("uid", home_lat="lat", home_lon="lon")
        km = (
            ((pl.col("lat") - pl.col("home_lat")) * 111.0) ** 2 + ((pl.col("lon") - pl.col("home_lon")) * 91.0) ** 2
        ).sqrt()
        near = (
            pings.filter(night).select("uid", "location_id").join(centres, on="location_id").join(homes, on="uid")
            .select(same_cell=(km < 0.05).mean(), within_one_cell=(km < 0.8).mean())
            .to_dicts()[0]
        )

    C.update_numbers(
        "places",
        {
            "users": n_users,
            "users_with_home": pick(places, "home").height,
            "users_with_work": pick(places, "work").height,
            "users_with_weak_work": int(weak.len()),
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
