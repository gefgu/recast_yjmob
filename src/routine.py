"""When and where pairs are co-present: meetings by class, context, hour and routine.

A "meeting" is a shared (day, 30-min bin, 500 m cell). It is a proxy for
co-presence, not an observed encounter. Pairs are processed one day at a time,
so memory is bounded by the busiest day.

Two units of counting are used and always named in column headers:
  pair_bins   one per pair per shared half hour
  person_bins one per participant of a pair_bin (so 2 x pair_bins)
"""

from __future__ import annotations

import numpy as np
import polars as pl

import common as C

H, W, O = 0, 1, 2
CONTEXT_NAMES = {  # unordered pair of purposes, coded 3*min + max
    0: "home-home",
    1: "home-work",
    2: "home-other",
    4: "work-work",
    5: "work-other",
    8: "other-other",
}
# Where a half hour sits in one person's observed day.
ROUTINE = [
    "at_work",
    "at_home",
    "elsewhere_before_work",  # work day, before the first work bin
    "elsewhere_between_work",  # work day, between first and last work bin
    "elsewhere_after_work_before_home",  # after the last work bin, no home bin since
    "elsewhere_after_returning_home",  # after the last work bin and a later home bin
    "elsewhere_no_work_that_day",  # no work-cell bin observed that day
    "elsewhere_user_has_no_work_cell",
]


def prepare_person_bins() -> pl.DataFrame:
    """Every observed bin with its purpose and routine category."""
    places = pl.read_parquet(C.WORK / "places.parquet").with_columns(
        purpose=pl.col("purpose").replace_strict(dict(zip(C.PURPOSES, range(3))), return_dtype=pl.UInt8)
    )
    has_work = places.filter(pl.col("purpose") == W).select("uid", has_work=pl.lit(True))
    df = (
        pl.read_parquet(C.WORK / "pings.parquet")
        .join(places, on=["uid", "location_id"], how="left")
        .with_columns(d=(pl.col("bin") // C.BINS_PER_DAY).cast(pl.UInt8), t=(pl.col("bin") % C.BINS_PER_DAY).cast(pl.UInt8))
        .drop("bin")
        .join(has_work, on="uid", how="left")
        .sort("uid", "d", "t")
    )
    work_t = pl.when(pl.col("purpose") == W).then(pl.col("t"))
    home_t = pl.when(pl.col("purpose") == H).then(pl.col("t"))
    df = df.with_columns(
        first_work=work_t.min().over("uid", "d"),
        last_work=work_t.max().over("uid", "d"),
        last_home_so_far=home_t.forward_fill().over("uid", "d"),
    )
    other = pl.col("purpose") == O
    routine = (
        pl.when(pl.col("purpose") == W)
        .then(0)
        .when(pl.col("purpose") == H)
        .then(1)
        .when(other & pl.col("has_work").is_null())
        .then(7)
        .when(pl.col("first_work").is_null())
        .then(6)
        .when(pl.col("t") < pl.col("first_work"))
        .then(2)
        .when(pl.col("t") < pl.col("last_work"))
        .then(3)
        .when(pl.col("last_home_so_far").is_null() | (pl.col("last_home_so_far") < pl.col("last_work")))
        .then(4)
        .otherwise(5)
        .cast(pl.UInt8)
    )
    return df.with_columns(routine=routine, work_observed=pl.col("first_work").is_not_null()).select(
        "uid", "location_id", "d", "t", "purpose", "routine", "work_observed"
    )


def load_pair_lookup():
    """Sorted (a, b) keys with their class code; a < b."""
    edges = pl.read_parquet(C.WORK / "edges.parquet", columns=["a", "b", "class"])
    keys = edges["a"].to_numpy().astype(np.int64) << 32 | edges["b"].to_numpy().astype(np.int64)
    classes = edges["class"].to_numpy()
    if not np.all(keys[1:] > keys[:-1]):
        order = np.argsort(keys, kind="stable")
        keys, classes = keys[order], classes[order]
    return keys, classes


def day_pairs(day: pl.DataFrame, keys: np.ndarray) -> pl.DataFrame:
    """Self-join one day on (t, cell); returns pair_bins with each pair's edge row."""
    left = day.select("t", "location_id", "uid", "purpose", "routine", "work_observed")
    pairs = left.join(left, on=["t", "location_id"], suffix="_b").filter(pl.col("uid") < pl.col("uid_b"))
    k = pairs["uid"].to_numpy().astype(np.int64) << 32 | pairs["uid_b"].to_numpy().astype(np.int64)
    idx = np.searchsorted(keys, k)
    assert np.array_equal(keys[idx], k), "a co-presence has no RECAST edge: presence rules disagree"
    return pairs.with_columns(edge=pl.Series(idx.astype(np.uint32)))


def main() -> None:
    C.ensure_dirs()
    with C.Stage("person bins"):
        person = prepare_person_bins()
        person.write_parquet(C.WORK / "person_bins.parquet")
        days = pl.read_parquet(C.WORK / "days.parquet")
        working = dict(zip(days["d"].to_list(), days["working_day"].to_list()))
        # Baseline: where observed half hours of everybody sit.
        baseline = (
            person.group_by("d", "t", "routine", "work_observed").agg(pl.len().alias("person_bins"))
        ).join(days.with_columns(pl.col("d").cast(pl.UInt8)), on="d")
        baseline = baseline.group_by("working_day", "t", "routine", "work_observed").agg(pl.col("person_bins").sum())
        by_day = person.partition_by("d", as_dict=True)
        del person

    with C.Stage("pair lookup"):
        keys, classes = load_pair_lookup()
        n_edges = keys.size
    pair_days = np.zeros(n_edges, dtype=np.uint8)
    pair_bins = np.zeros(n_edges, dtype=np.uint16)
    # per pair: half hours in each of 9 context codes (only 6 used)
    pair_context = np.zeros((n_edges, 9), dtype=np.uint16)

    by_hour, by_routine, meeting_days_context, person_meetings = [], [], [], []
    by_occupancy, by_cell = [], []
    with C.Stage("meetings, day by day"):
        for d in sorted(k[0] for k in by_day):
            day = by_day.pop((d,))
            pairs = day_pairs(day, keys)
            edge = pairs["edge"].to_numpy()
            context = (3 * np.minimum(pairs["purpose"].to_numpy(), pairs["purpose_b"].to_numpy())
                       + np.maximum(pairs["purpose"].to_numpy(), pairs["purpose_b"].to_numpy())).astype(np.uint8)
            cls = classes[edge]
            pairs = pairs.with_columns(context=pl.Series(context), **{"class": pl.Series(cls)})
            # how crowded is the cell during the half hour in which the pair "meets"
            occupancy = day.group_by("t", "location_id").agg(people=pl.len())
            by_occupancy.append(
                pairs.select("class", "t", "location_id").join(occupancy, on=["t", "location_id"])
                .group_by("class", "people").agg(pl.len().alias("pair_bins"))
            )
            by_cell.append(pairs.group_by("class", "location_id").agg(pl.len().alias("pair_bins")))
            np.add.at(pair_bins, edge, 1)
            np.add.at(pair_context, (edge, context), 1)
            pair_days[np.unique(edge)] += 1
            wd = working[d]
            by_hour.append(pairs.group_by("class", "context", "t").agg(pl.len().alias("pair_bins")).with_columns(working_day=pl.lit(wd)))
            sides = pl.concat(
                [
                    pairs.select("uid", "class", "t", routine="routine", work_observed="work_observed"),
                    pairs.select(pl.col("uid_b").alias("uid"), "class", "t", routine="routine_b", work_observed="work_observed_b"),
                ]
            )
            # which classes each person was co-present with in each half hour (bit k = class k)
            person_meetings.append(
                sides.group_by("uid", "t")
                .agg([(pl.col("class") == k).any().alias(f"c{k}") for k in range(4)])
                .select("uid", pl.lit(d, dtype=pl.UInt8).alias("d"), "t",
                        mask=sum((pl.col(f"c{k}").cast(pl.UInt8) * (1 << k) for k in range(4)), pl.lit(0, dtype=pl.UInt8)).cast(pl.UInt8))
            )
            by_routine.append(
                sides.group_by("class", "t", "routine", "work_observed").agg(pl.len().alias("person_bins")).with_columns(working_day=pl.lit(wd))
            )
            # meeting-day level: each (pair, day) counts once per context it showed
            meeting_days_context.append(
                pairs.select("edge", "class", "context").unique().group_by("class", "context").agg(pl.len().alias("pair_days"))
                .with_columns(working_day=pl.lit(wd))
            )

    with C.Stage("tables"):
        pl.concat(person_meetings).sort("uid", "d", "t").write_parquet(C.WORK / "person_meetings.parquet")
        del person_meetings
        context_name = pl.col("context").replace_strict(CONTEXT_NAMES, return_dtype=pl.String)
        class_name = pl.col("class").replace_strict(dict(enumerate(C.CLASS_NAMES)), return_dtype=pl.String)
        routine_name = pl.col("routine").replace_strict(dict(enumerate(ROUTINE)), return_dtype=pl.String)

        hour = (
            pl.concat(by_hour).group_by("class", "context", "working_day", "t").agg(pl.col("pair_bins").sum())
            .sort("class", "context", "working_day", "t")
        )
        C.write_csv(
            hour.select(class_name, context_name.alias("context"), "working_day", "t", (pl.col("t") * 0.5).alias("hour"), "pair_bins"),
            "meetings_by_hour_context.csv",
        )
        routine = (
            pl.concat(by_routine).group_by("class", "routine", "work_observed", "working_day", "t").agg(pl.col("person_bins").sum())
            .sort("class", "routine", "work_observed", "working_day", "t")
        )
        base = baseline.with_columns(pl.col("t").cast(pl.UInt8))
        routine_all = pl.concat(
            [
                routine.select(class_name, "routine", "work_observed", "working_day", "t", pl.col("person_bins").cast(pl.Int64)),
                base.select(pl.lit("All observed time (baseline)").alias("class"), "routine", "work_observed", "working_day", "t",
                            pl.col("person_bins").cast(pl.Int64)).sort("routine", "work_observed", "working_day", "t"),
            ]
        )
        C.write_csv(routine_all.with_columns(routine_name.alias("routine")), "meetings_by_routine.csv")

        occupancy = pl.concat(by_occupancy).group_by("class", "people").agg(pl.col("pair_bins").sum()).sort("class", "people")
        C.write_csv(occupancy.select(class_name, pl.col("people").alias("people_in_cell"), "pair_bins"), "meetings_by_cell_occupancy.csv")
        cells = pl.concat(by_cell).group_by("class", "location_id").agg(pl.col("pair_bins").sum())

        context_days = (
            pl.concat(meeting_days_context).group_by("class", "context", "working_day").agg(pl.col("pair_days").sum())
            .sort("class", "context", "working_day")
        )
        C.write_csv(context_days.select(class_name, context_name.alias("context"), "working_day", "pair_days"), "meeting_days_by_context.csv")

        # Per pair. pair_days must equal RECAST's persistence * days.
        edges = pl.read_parquet(C.WORK / "edges.parquet")
        ekeys = edges["a"].to_numpy().astype(np.int64) << 32 | edges["b"].to_numpy().astype(np.int64)
        position = np.searchsorted(keys, ekeys)
        assert np.array_equal(pair_days[position], edges["days"].to_numpy()), "meeting days differ from fastmob persistence"
        del edges, ekeys, position

        codes = np.array(list(CONTEXT_NAMES))
        columns = pair_context[:, codes]
        dominant = codes[np.argmax(columns, axis=1)].astype(np.uint8)
        tied = (columns == columns.max(axis=1, keepdims=True)).sum(axis=1) > 1
        pairs = pl.DataFrame(
            {"class": classes, "days": pair_days, "bins": pair_bins, "dominant": dominant, "tied": tied}
        )
        distribution = pairs.group_by("class", "days").agg(pl.len().alias("pairs")).sort("class", "days")
        C.write_csv(distribution.select(class_name, pl.col("days").alias("meeting_days"), "pairs"), "meeting_days_distribution.csv")
        distribution = pairs.group_by("class", "bins").agg(pl.len().alias("pairs")).sort("class", "bins")
        C.write_csv(
            distribution.select(class_name, (pl.col("bins") * 0.5).alias("meeting_hours"), "pairs"), "meeting_hours_distribution.csv"
        )
        dom = pairs.group_by("class", "dominant", "tied").agg(pl.len().alias("pairs")).sort("class", "dominant", "tied")
        C.write_csv(
            dom.select(class_name, pl.col("dominant").replace_strict(CONTEXT_NAMES, return_dtype=pl.String).alias("dominant_context"), "tied", "pairs"),
            "pair_dominant_context.csv",
        )

        summary = {}
        total_hour = hour.group_by("class", "context").agg(pl.col("pair_bins").sum())
        for k, name in enumerate(C.CLASS_NAMES):
            mask = classes == k
            c = total_hour.filter(pl.col("class") == k)
            n = c["pair_bins"].sum()
            r = routine.filter(pl.col("class") == k).group_by("routine").agg(pl.col("person_bins").sum())
            m = r["person_bins"].sum()
            summary[name] = {
                "pairs": int(mask.sum()),
                "pair_bins": int(n),
                "meeting_days_median": float(np.median(pair_days[mask])),
                "meeting_days_mean": float(pair_days[mask].mean()),
                "meeting_hours_median": float(np.median(pair_bins[mask]) * 0.5),
                "meeting_hours_mean": float(pair_bins[mask].mean() * 0.5),
                "meeting_hours_per_meeting_day": float(pair_bins[mask].sum() * 0.5 / pair_days[mask].sum()),
                "context_share_of_pair_bins": {
                    CONTEXT_NAMES[x]: v / n for x, v in sorted(zip(c["context"].to_list(), c["pair_bins"].to_list()))
                },
                "routine_share_of_person_bins": {
                    ROUTINE[x]: v / m for x, v in sorted(zip(r["routine"].to_list(), r["person_bins"].to_list()))
                },
                "share_of_person_bins_on_days_without_observed_work": float(
                    routine.filter((pl.col("class") == k) & ~pl.col("work_observed"))["person_bins"].sum() / m
                ),
                "share_of_pair_bins_on_non_working_days": float(
                    hour.filter((pl.col("class") == k) & ~pl.col("working_day"))["pair_bins"].sum() / n
                ),
            }
        # How skewed are partner counts, and how crowded / concentrated are the meetings?
        counts = pl.read_parquet(C.WORK / "user_class_counts.parquet")
        top = max(counts.height // 100, 1)
        for k, name in enumerate(C.CLASS_NAMES):
            col = np.sort(counts[name].to_numpy())
            have = col[col > 0]
            o = occupancy.filter(pl.col("class") == k)
            cumulative = np.cumsum(o["pair_bins"].to_numpy())
            quantile = lambda q: int(o["people"][int(np.searchsorted(cumulative, q * cumulative[-1]))])
            per_cell = np.sort(cells.filter(pl.col("class") == k)["pair_bins"].to_numpy())[::-1]
            summary[name] |= {
                "users_with_at_least_one": int(have.size),
                "partners_among_users_with_at_least_one": {
                    "median": float(np.median(have)), "mean": float(have.mean()), "p90": float(np.quantile(have, 0.9))
                },
                "share_of_partner_links_held_by_top_1pct_users": float(col[-top:].sum() / col.sum()),
                "people_in_cell_during_meeting": {"p25": quantile(0.25), "median": quantile(0.5), "p75": quantile(0.75)},
                "share_of_pair_bins_in_busiest_100_cells": float(per_cell[:100].sum() / per_cell.sum()),
                "cells_holding_half_of_pair_bins": int(np.searchsorted(np.cumsum(per_cell), per_cell.sum() / 2) + 1),
            }
        b = baseline.group_by("routine").agg(pl.col("person_bins").sum())
        m = b["person_bins"].sum()
        C.update_numbers(
            "meetings",
            {
                "total_pair_bins": int(pair_bins.astype(np.int64).sum()),
                "by_class": summary,
                "baseline_routine_share_of_observed_time": {
                    ROUTINE[x]: v / m for x, v in sorted(zip(b["routine"].to_list(), b["person_bins"].to_list()))
                },
                "baseline_share_of_observed_time_on_days_without_observed_work": float(
                    baseline.filter(~pl.col("work_observed"))["person_bins"].sum() / m
                ),
                "baseline_share_of_observed_time_on_non_working_days": float(
                    baseline.filter(~pl.col("working_day"))["person_bins"].sum() / m
                ),
            },
        )


if __name__ == "__main__":
    main()
