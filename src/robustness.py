"""Robustness run: no contacts from crowded cells.

Rule, fixed before the run and computed without looking at any contact class:
the cap is the 95th percentile of "number of users staying in my cell during
this half hour", taken over all stay person half hours (staydef.py). A (cell, half hour)
group above the cap creates no contact for any of its members, so about 5% of
stay time stops counting. Everything else is unchanged: RECAST (own null
model and thresholds), home/work labels, routine categories and motif stays.

Needs the work/ directory of a finished headline run. Writes results/robustness/
and never touches the headline files. FF_CROWD_QUANTILE changes the percentile.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import polars as pl

import common as C
from prepare import merge_stays

QUANTILE = float(os.environ.get("FF_CROWD_QUANTILE", "0.95"))
SRC = Path(__file__).resolve().parent


def filtered_inputs(work: Path, results: Path) -> dict:
    # the crowd is the number of users with a stay covering that cell and half hour
    pings = pl.read_parquet(C.WORK / "stay_bins.parquet").with_columns(people=pl.len().over("location_id", "bin"))
    dist = pings.group_by("people").agg(person_bins=pl.len()).sort("people")
    people = dist["people"].to_numpy().astype(np.int64)
    person_bins = dist["person_bins"].to_numpy().astype(np.int64)
    groups = person_bins // people
    pairs = groups * people * (people - 1) // 2
    cumulative = np.cumsum(person_bins) / person_bins.sum()
    cap = int(people[np.searchsorted(cumulative, QUANTILE)])
    table = pl.DataFrame(
        {
            "people_in_cell": people,
            "cell_half_hours": groups,
            "person_half_hours": person_bins,
            "pair_half_hours": pairs,
            "cumulative_share_cell_half_hours": np.cumsum(groups) / groups.sum(),
            "cumulative_share_person_half_hours": cumulative,
            "cumulative_share_pair_half_hours": np.cumsum(pairs) / pairs.sum(),
        }
    )
    # sizes under 10 are kept only when enough separate groups share them
    table = table.filter((pl.col("people_in_cell") >= C.MIN_CELL_USERS) | (pl.col("cell_half_hours") >= C.MIN_PAIRS))
    table.write_csv(results / "crowd_distribution.csv", float_precision=8)
    kept = pings.filter(pl.col("people") <= cap).drop("people")
    merge_stays(kept).write_parquet(work / "stays.parquet")
    return {
        "crowd_quantile_of_person_half_hours": QUANTILE,
        "max_people_in_cell": cap,
        "share_person_half_hours_removed": 1 - kept.height / pings.height,
        "share_cell_half_hours_removed": float(groups[people > cap].sum() / groups.sum()),
        "share_pair_half_hours_removed": float(pairs[people > cap].sum() / pairs.sum()),
        "users_without_remaining_presence": C.censor(pings["uid"].n_unique() - kept["uid"].n_unique()),
    }


def get(data: dict, path: str):
    for key in path.split("/"):
        if isinstance(data, list):
            key = int(key)
        elif not isinstance(data, dict) or key not in data:
            return None
        data = data[key]
    return data if isinstance(data, (int, float)) else None


def comparison(headline: dict, robust: dict, extra: list[str] = []) -> pl.DataFrame:
    metrics = [
        "recast/observed_edges",
        "recast/persistence_threshold_days",
        "recast/overlap_threshold",
        "recast/users_with_no_friend_and_no_bridge",
        "recast/mean_overlap_observed",
        "recast/mean_overlap_null",
        "recast/mean_meeting_days_observed",
        "recast/mean_meeting_days_null",
        "recast/mean_daily_degree/observed",
        "recast/aggregate_graph/observed/mean_degree",
        "meetings/total_pair_half_hours",
    ]
    contexts = ("home-home", "home-work", "home-other", "work-work", "work-other", "other-other")
    routines = ("at_work", "at_home", "elsewhere_before_work", "elsewhere_between_work",
                "elsewhere_after_work_before_home", "elsewhere_no_work_that_day")
    times = [f"routine_share/{r}" for r in routines] + ["share_on_days_without_observed_work", "share_on_non_working_days"]
    times += [f"hour_of_day_share/{h}" for h in (8, 12, 18)]
    for name in C.CLASS_NAMES:
        p = f"recast/partners_per_user/{name}/"
        metrics += [p + k for k in ("edges", "edge_share", "share_with_zero", "median",
                                    "median_among_users_with_at_least_one", "p75", "p90", "p99", "mean")]
        metrics += [p + f"distribution_share_of_users/{b}" for b in ("0", "1-4", "5-19", "20-99", "100-499", "500+")]
        m = f"meetings/by_class/{name}/"
        metrics += [m + k for k in ("users_with_at_least_one", "share_of_partner_links_held_by_top_1pct_users",
                                    "meeting_days_median", "meeting_hours_median", "person_half_hours")]
        metrics += [m + f"crowding/{k}" for k in (
            "people_in_cell_per_person_half_hour/median", "share_of_person_half_hours_in_busiest_100_cells",
            "cells_holding_half_of_person_half_hours", "people_in_cell_per_pair_half_hour/median",
            "share_of_pair_half_hours_in_busiest_100_cells", "cells_holding_half_of_pair_half_hours")]
        metrics += [m + f"context_share/{c}" for c in contexts]
        metrics += [m + t for t in times]
        metrics += [m + "baseline_users_with_this_class/" + t for t in times]
        metrics += [m + f"pair_weighted/context_share_of_pair_half_hours/{c}" for c in contexts]
    metrics += [f"motifs/friend_copresence_share_{k}" for k in ("at_motif_nodes", "at_the_home_node", "in_published_motif_ids")]
    metrics += [
        "motifs/share_of_all_observed_user_days_meeting_a_friend",
        "motifs/share_of_all_observed_user_days_meeting_a_friend_among_users_with_friends",
        "motifs/share_of_all_observed_user_days_meeting_a_bridge",
    ]
    for subset in ("all", "friend_met", "user_has_no_friend"):
        metrics += [f"motifs/subsets/{subset}/of_all_observed_user_days/{k}"
                    for k in ("share_no_stay_observed", "share_never_a_home_stay", "share_home_only", "share_two_places",
                              "share_three_places", "share_more_than_6_places")]
    metrics = [*extra, *metrics]
    rows = [{"metric": m, "headline": get(headline, m), "robustness": get(robust, m)} for m in metrics]
    return pl.DataFrame(rows, schema={"metric": pl.String, "headline": pl.Float64, "robustness": pl.Float64}, strict=False)


def main() -> None:
    headline_numbers = C.RESULTS / "numbers.json"
    if not headline_numbers.exists() or not (C.WORK / "places.parquet").exists():
        raise SystemExit("run the headline pipeline first (work/ and results/numbers.json are needed)")
    work, results = C.WORK / "robustness", C.RESULTS / "robustness"
    work.mkdir(parents=True, exist_ok=True)
    results.mkdir(parents=True, exist_ok=True)
    for old in [*results.glob("*.csv"), *results.glob("*.json")]:
        old.unlink()
    for name in ("cells.parquet", "days.parquet", "pings.parquet", "places.parquet", "weak_work_users.parquet",
                 "stay_table.parquet", "stay_bins.parquet"):
        shutil.copyfile(C.WORK / name, work / name)
    with C.Stage("crowd filter"):
        info = filtered_inputs(work, results)
    (results / "numbers.json").write_text(json.dumps({"filter": info}, indent=2, sort_keys=True) + "\n")
    print(info, flush=True)

    env = os.environ | {
        "FF_WORK": str(work), "FF_RESULTS": str(results), "FF_MAX_CELL_CROWD": str(info["max_people_in_cell"])
    }
    for stage in ("recast", "routine", "motifs"):
        print(f"=== robustness {stage}", flush=True)
        subprocess.run([sys.executable, str(SRC / f"{stage}.py")], env=env, check=True)

    table = comparison(json.loads(headline_numbers.read_text()), json.loads((results / "numbers.json").read_text()))
    table.write_csv(results / "headline_vs_robustness.csv", float_precision=6)


if __name__ == "__main__":
    main()
