"""When and where users are co-present: meetings by class, context, hour and routine.

A "meeting" is a shared (day, 30-min bin, 500 m cell). It is a proxy for
co-presence, not an observed encounter. Pairs are processed one day at a time,
so memory is bounded by the busiest day.

Two units of counting, always named:
  person half hours  one per (user, half hour) with at least one partner of the
                     class, however many partners. PRIMARY.
  pair half hours    one per pair per shared half hour ("sides" = one per member).
                     Grows with the square of a crowd, so busy cells dominate it.
For context, a person half hour with several partners is split between the
contexts of those partners, so it still counts once.

"work" is the most frequent weekday daytime cell, not a verified workplace.
Presence is stay time (staydef.py). Baselines are all stay half hours of the
users who have at least one partner of the class (in the robustness run, only
those that can create contacts).
"""

from __future__ import annotations

import json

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
CONTEXT_CODES = list(CONTEXT_NAMES)
CONTEXT_INDEX = np.zeros(9, dtype=np.uint8)
CONTEXT_INDEX[CONTEXT_CODES] = np.arange(len(CONTEXT_CODES))
CONTEXT_LABELS = list(CONTEXT_NAMES.values())
SCALE = 1_000_000_000  # integer weights, so that sums do not depend on thread order
ALL_USERS = 4  # baseline group index after the four classes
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
    """Every half hour of stay time with its purpose and routine category.

    Routine categories (before work, after work, no work that day) are read from
    the person's stays; home and work cells come from places.py.
    """
    places = pl.read_parquet(C.WORK / "places.parquet").with_columns(
        purpose=pl.col("purpose").replace_strict(dict(zip(C.PURPOSES, range(3))), return_dtype=pl.UInt8)
    )
    has_work = places.filter(pl.col("purpose") == W).select("uid", has_work=pl.lit(True))
    covered = pl.read_parquet(C.WORK / "stay_bins.parquet")
    if C.CROWD_CAP:
        # routine categories still use all stay time; only contacts are restricted
        covered = covered.with_columns(eligible=pl.len().over("location_id", "bin") <= C.CROWD_CAP)
    df = (
        covered.join(places, on=["uid", "location_id"], how="left")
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
        "uid", "location_id", "d", "t", "purpose", "routine", "work_observed", "observed", *(["eligible"] if C.CROWD_CAP else [])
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
    left = day.select("t", "location_id", "uid", "purpose", "routine", "work_observed", "observed")
    pairs = left.join(left, on=["t", "location_id"], suffix="_b").filter(pl.col("uid") < pl.col("uid_b"))
    k = pairs["uid"].to_numpy().astype(np.int64) << 32 | pairs["uid_b"].to_numpy().astype(np.int64)
    idx = np.searchsorted(keys, k)
    assert np.array_equal(keys[idx], k), "a co-presence has no RECAST edge: presence rules disagree"
    return pairs.with_columns(edge=pl.Series(idx.astype(np.uint32)))


class Seen:
    """Which users contribute to each row, to apply the fewer-than-10 rule exactly."""

    def __init__(self, shape: tuple[int, ...], users: int):
        self.shape = shape
        self.bits = np.zeros((int(np.prod(shape)), users), dtype=bool)

    def add(self, indexes: list[np.ndarray], users: np.ndarray) -> None:
        self.bits[np.ravel_multi_index([np.asarray(i, dtype=np.int64) for i in indexes], self.shape), users] = True

    def counts(self) -> np.ndarray:
        return self.bits.sum(axis=1).reshape(self.shape)

    def table(self, names: list[str]) -> pl.DataFrame:
        counts = self.counts()
        index = np.nonzero(counts)
        return pl.DataFrame({n: i for n, i in zip(names, index)} | {"users": counts[index]})


def column(frame: pl.DataFrame, name: str) -> np.ndarray:
    values = frame[name].to_numpy()
    return values.astype(np.int64) if values.dtype == bool else values


def shares(frame: pl.DataFrame, key: str, value: str, names, allowed=None) -> dict:
    """Share of ``value`` per ``key``; categories describing < 10 users are left out."""
    total = frame[value].sum()
    grouped = frame.group_by(key).agg(pl.col(value).sum()).sort(key)
    return {
        names[k]: v / total
        for k, v in grouped.iter_rows()
        if allowed is None or k in allowed
    }


def describe_time(frame: pl.DataFrame, value: str, allowed: set) -> dict:
    """Routine, day type and hour of day of a (routine, work_observed, working_day, t, value) table."""
    total = frame[value].sum()
    hours = frame.group_by(hour=pl.col("t") // 2).agg(pl.col(value).sum()).sort("hour")
    by_hour = dict(zip(hours["hour"].to_list(), hours[value].to_list()))
    return {
        "routine_share": shares(frame, "routine", value, ROUTINE, allowed),
        "share_on_days_without_observed_work": frame.filter(~pl.col("work_observed"))[value].sum() / total,
        "share_on_non_working_days": frame.filter(~pl.col("working_day"))[value].sum() / total,
        "hour_of_day_share": [by_hour.get(h, 0) / total for h in range(24)],
    }


def binned_pairs(frame: pl.DataFrame, value: str, low: str, high: str, scale: float = 1, open_top: bool = False) -> pl.DataFrame:
    """Merge consecutive values of one class until each row has MIN_PAIRS pairs."""
    rows = []
    for k, name in enumerate(C.CLASS_NAMES):
        part = frame.filter(pl.col("class") == k).sort(value)
        bins = C.merge_bins(part["pairs"].to_list(), C.MIN_PAIRS)
        for i, (lo, hi) in enumerate(bins):
            n = int(part["pairs"][lo : hi + 1].sum())
            if n >= C.MIN_PAIRS:
                rows.append({"class": name, low: part[value][lo] * scale,
                             high: None if open_top and i == len(bins) - 1 else part[value][hi] * scale, "pairs": n})
    return pl.DataFrame(rows, infer_schema_length=None)


def main() -> None:
    C.ensure_dirs()
    with C.Stage("person bins"):
        person = prepare_person_bins()
        person.write_parquet(C.WORK / "person_bins.parquet")
        days = pl.read_parquet(C.WORK / "days.parquet")
        working = dict(zip(days["d"].to_list(), days["working_day"].to_list()))
        counts = pl.read_parquet(C.WORK / "user_class_counts.parquet").sort("uid")
        users = counts.height
        has_partner = np.stack([counts[name].to_numpy() > 0 for name in C.CLASS_NAMES])
        by_day = person.partition_by("d", as_dict=True)
        del person

    with C.Stage("pair lookup"):
        keys, classes = load_pair_lookup()
        n_edges = keys.size
    pair_days = np.zeros(n_edges, dtype=np.uint8)
    pair_bins = np.zeros(n_edges, dtype=np.uint16)
    # per pair: half hours in each of 9 context codes (only 6 used)
    pair_context = np.zeros((n_edges, 9), dtype=np.uint16)

    n_routine = len(ROUTINE)
    seen_routine = Seen((4, n_routine, 2, 2, 48), users)  # class, routine, work_observed, working_day, t
    seen_base = Seen((5, n_routine, 2, 2, 48), users)
    seen_context = Seen((4, 6, 2, 48), users)  # class, context, working_day, t
    seen_occupancy = Seen((4, 512), users)
    seen_context_days = Seen((4, 6, 2), users)
    acc = {name: [] for name in (
        "routine_person", "routine_sides", "base", "context_person", "context_pair",
        "occupancy_person", "occupancy_pair", "cell_person", "cell_pair", "context_days", "meetings",
        "filled_person", "filled_pair")}
    routine_keys = ["class", "routine", "work_observed", "t"]

    with C.Stage("meetings, day by day"):
        for d in sorted(k[0] for k in by_day):
            day = by_day.pop((d,))
            if C.CROWD_CAP:
                day = day.filter("eligible")  # contacts and baseline: time that can create contacts
            wd = working[d]
            flag = pl.lit(wd).alias("working_day")

            uid = day["uid"].to_numpy()
            for group in range(5):
                mine = day if group == ALL_USERS else day.filter(pl.Series(has_partner[group][uid]))
                acc["base"].append(mine.group_by("routine", "work_observed", "t").agg(n=pl.len()).with_columns(flag, group=pl.lit(group)))
                n = mine.height
                seen_base.add([np.full(n, group), column(mine, "routine"), column(mine, "work_observed"),
                               np.full(n, int(wd)), column(mine, "t")], column(mine, "uid"))

            pairs = day_pairs(day, keys)
            edge = pairs["edge"].to_numpy()
            context = (3 * np.minimum(pairs["purpose"].to_numpy(), pairs["purpose_b"].to_numpy())
                       + np.maximum(pairs["purpose"].to_numpy(), pairs["purpose_b"].to_numpy())).astype(np.uint8)
            pairs = pairs.with_columns(context=pl.Series(CONTEXT_INDEX[context]), **{"class": pl.Series(classes[edge])})
            np.add.at(pair_bins, edge, 1)
            np.add.at(pair_context, (edge, context), 1)
            pair_days[np.unique(edge)] += 1

            shared = ["class", "context", "t", "location_id"]
            sides = pl.concat(
                [
                    pairs.select("uid", *shared, routine="routine", work_observed="work_observed", observed="observed"),
                    pairs.select(pl.col("uid_b").alias("uid"), *shared, routine="routine_b", work_observed="work_observed_b",
                                 observed="observed_b"),
                ]
            )
            # one row per person half hour, class and context, weights summing to SCALE per person half hour
            weighted = (
                sides.group_by("uid", "t", "class", "location_id", "routine", "work_observed", "observed", "context")
                .agg(partners=pl.len().cast(pl.Int64))
                .with_columns(weight=(pl.col("partners") * SCALE / pl.col("partners").sum().over("uid", "t", "class")).round().cast(pl.Int64))
            )
            persons = weighted.select("uid", "t", "class", "location_id", "routine", "work_observed", "observed").unique()
            # inferred time: how much co-presence rests on a filled half hour
            acc["filled_person"].append(persons.group_by("class").agg(n=pl.len(), filled=(~pl.col("observed")).sum()))
            acc["filled_pair"].append(pairs.group_by("class").agg(n=pl.len(), filled=(~(pl.col("observed") & pl.col("observed_b"))).sum()))

            acc["routine_person"].append(persons.group_by(routine_keys).agg(n=pl.len()).with_columns(flag))
            acc["routine_sides"].append(sides.group_by(routine_keys).agg(n=pl.len()).with_columns(flag))
            n = persons.height
            seen_routine.add([column(persons, "class"), column(persons, "routine"), column(persons, "work_observed"),
                              np.full(n, int(wd)), column(persons, "t")], column(persons, "uid"))
            acc["context_person"].append(weighted.group_by("class", "context", "t").agg(n=pl.col("weight").sum()).with_columns(flag))
            acc["context_pair"].append(pairs.group_by("class", "context", "t").agg(n=pl.len()).with_columns(flag))
            seen_context.add([column(weighted, "class"), column(weighted, "context"), np.full(weighted.height, int(wd)),
                              column(weighted, "t")], column(weighted, "uid"))

            # how crowded is the cell during the half hour of the meeting
            occupancy = day.group_by("t", "location_id").agg(people=pl.len())
            crowded = persons.join(occupancy, on=["t", "location_id"])
            acc["occupancy_person"].append(crowded.group_by("class", "people").agg(n=pl.len()))
            seen_occupancy.add([column(crowded, "class"), column(crowded, "people")], column(crowded, "uid"))
            acc["occupancy_pair"].append(
                pairs.select("class", "t", "location_id").join(occupancy, on=["t", "location_id"])
                .group_by("class", "people").agg(n=pl.len())
            )
            acc["cell_person"].append(persons.group_by("class", "location_id").agg(n=pl.len()))
            acc["cell_pair"].append(pairs.group_by("class", "location_id").agg(n=pl.len()))

            # meeting-day level: each (pair, day) counts once per context it showed
            pair_day = pairs.select("edge", "uid", "uid_b", "class", "context").unique()
            acc["context_days"].append(pair_day.group_by("class", "context").agg(n=pl.len()).with_columns(flag))
            for side in ("uid", "uid_b"):
                seen_context_days.add([column(pair_day, "class"), column(pair_day, "context"),
                                       np.full(pair_day.height, int(wd))], column(pair_day, side))

            # which classes each person was co-present with in each half hour (bit k = class k)
            acc["meetings"].append(
                persons.group_by("uid", "t")
                .agg([(pl.col("class") == k).any().alias(f"c{k}") for k in range(4)])
                .select("uid", pl.lit(d, dtype=pl.UInt8).alias("d"), "t",
                        mask=sum((pl.col(f"c{k}").cast(pl.UInt8) * (1 << k) for k in range(4)), pl.lit(0, dtype=pl.UInt8)).cast(pl.UInt8))
            )

    with C.Stage("tables"):
        pl.concat(acc.pop("meetings")).sort("uid", "d", "t").write_parquet(C.WORK / "person_meetings.parquet")

        def total(name: str, by: list[str]) -> pl.DataFrame:
            return pl.concat(acc[name]).group_by(by).agg(pl.col("n").cast(pl.Int64).sum()).sort(by)

        routine = total("routine_person", [*routine_keys, "working_day"])
        sides = total("routine_sides", [*routine_keys, "working_day"])
        base = total("base", ["group", "routine", "work_observed", "t", "working_day"])
        context_person = total("context_person", ["class", "context", "t", "working_day"])
        context_pair = total("context_pair", ["class", "context", "t", "working_day"])
        occupancy_person = total("occupancy_person", ["class", "people"])
        occupancy_pair = total("occupancy_pair", ["class", "people"])
        cell_person = total("cell_person", ["class", "location_id"])
        cell_pair = total("cell_pair", ["class", "location_id"])
        context_days = total("context_days", ["class", "context", "working_day"])

        class_name = pl.col("class").replace_strict(dict(enumerate(C.CLASS_NAMES)), return_dtype=pl.String)
        context_name = pl.col("context").replace_strict(dict(enumerate(CONTEXT_LABELS)), return_dtype=pl.String)
        routine_name = pl.col("routine").replace_strict(dict(enumerate(ROUTINE)), return_dtype=pl.String)
        withheld = {}

        def publish(frame: pl.DataFrame, seen: Seen, names: list[str], on: list[str], label: str) -> pl.DataFrame:
            found = seen.table(names).with_columns(pl.col(n).cast(frame.schema[n]) if frame.schema[n] != pl.Boolean
                                                   else pl.col(n).cast(pl.Boolean) for n in on)
            out = frame.join(found, on=on, how="left")
            assert out["users"].null_count() == 0
            withheld[label] = out.filter(pl.col("users") < C.MIN_CELL_USERS).height
            return out.filter(pl.col("users") >= C.MIN_CELL_USERS).sort(on)

        # routine table: classes (person and pair-side counts) followed by the baselines
        keys_r = [*routine_keys, "working_day"]
        table = routine.rename({"n": "person_half_hours"}).join(sides.rename({"n": "pair_half_hour_sides"}), on=keys_r)
        table = publish(table, seen_routine, ["class", "routine", "work_observed", "working_day", "t"],
                        ["class", "routine", "work_observed", "working_day", "t"], "meetings_by_routine")
        baseline_table = publish(base.rename({"group": "class", "n": "person_half_hours"}), seen_base,
                                 ["class", "routine", "work_observed", "working_day", "t"],
                                 ["class", "routine", "work_observed", "working_day", "t"], "meetings_by_routine_baselines")
        labels = {k: f"baseline: users with {name}" for k, name in enumerate(C.CLASS_NAMES)} | {ALL_USERS: "baseline: all users"}
        order = ["class", "routine", "work_observed", "working_day", "t", "hour", "person_half_hours", "pair_half_hour_sides", "users"]
        C.write_csv(
            pl.concat(
                [
                    table.with_columns(class_name, routine_name, hour=pl.col("t") * 0.5).select(order),
                    baseline_table.with_columns(
                        pl.col("class").replace_strict(labels, return_dtype=pl.String), routine_name,
                        hour=pl.col("t") * 0.5, pair_half_hour_sides=pl.lit(None, dtype=pl.Int64),
                    ).select(order),
                ],
                how="vertical_relaxed",
            ),
            "meetings_by_routine.csv",
        )

        keys_c = ["class", "context", "t", "working_day"]
        table = context_person.rename({"n": "weight"}).join(context_pair.rename({"n": "pair_half_hours"}), on=keys_c)
        table = publish(table, seen_context, ["class", "context", "working_day", "t"],
                        ["class", "context", "working_day", "t"], "meetings_by_hour_context")
        C.write_csv(
            table.with_columns(class_name, context_name, hour=pl.col("t") * 0.5, person_half_hours=pl.col("weight") / SCALE)
            .select("class", "context", "working_day", "t", "hour", "person_half_hours", "pair_half_hours", "users"),
            "meetings_by_hour_context.csv",
        )

        table = occupancy_person.rename({"n": "person_half_hours"}).join(
            occupancy_pair.rename({"n": "pair_half_hours"}), on=["class", "people"]
        )
        table = publish(table, seen_occupancy, ["class", "people"], ["class", "people"], "meetings_by_cell_occupancy")
        C.write_csv(
            table.select(class_name, pl.col("people").alias("people_in_cell"), "person_half_hours", "pair_half_hours", "users"),
            "meetings_by_cell_occupancy.csv",
        )

        table = publish(context_days.rename({"n": "pair_days"}), seen_context_days, ["class", "context", "working_day"],
                        ["class", "context", "working_day"], "meeting_days_by_context")
        C.write_csv(table.select(class_name, context_name, "working_day", "pair_days", "users"), "meeting_days_by_context.csv")

        # Per pair. pair_days must equal RECAST's persistence * days.
        edges = pl.read_parquet(C.WORK / "edges.parquet", columns=["a", "b", "days"])
        ekeys = edges["a"].to_numpy().astype(np.int64) << 32 | edges["b"].to_numpy().astype(np.int64)
        position = np.searchsorted(keys, ekeys)
        assert np.array_equal(pair_days[position], edges["days"].to_numpy()), "meeting days differ from fastmob persistence"
        del edges, ekeys, position

        codes = np.array(CONTEXT_CODES)
        columns = pair_context[:, codes]
        dominant = codes[np.argmax(columns, axis=1)].astype(np.uint8)
        tied = (columns == columns.max(axis=1, keepdims=True)).sum(axis=1) > 1
        pairs = pl.DataFrame(
            {"class": classes, "days": pair_days, "bins": pair_bins, "dominant": dominant, "tied": tied}
        )
        distribution = pairs.group_by("class", "days").agg(pairs=pl.len())
        C.write_csv(binned_pairs(distribution, "days", "meeting_days_low", "meeting_days_high"), "meeting_days_distribution.csv")
        distribution = pairs.group_by("class", "bins").agg(pairs=pl.len())
        C.write_csv(
            binned_pairs(distribution, "bins", "meeting_hours_low", "meeting_hours_high", scale=0.5, open_top=True),
            "meeting_hours_distribution.csv",
        )
        dom = pairs.group_by("class", "dominant", "tied").agg(pairs=pl.len()).sort("class", "dominant", "tied")
        C.write_csv(
            dom.filter(pl.col("pairs") >= C.MIN_PAIRS).select(
                class_name, pl.col("dominant").replace_strict(CONTEXT_NAMES, return_dtype=pl.String).alias("dominant_context"), "tied", "pairs"
            ),
            "pair_dominant_context.csv",
        )

        def allowed_routines(seen: Seen, k: int) -> set:
            return {r for r in range(n_routine) if seen.bits.reshape(*seen.shape, users)[k, r].any(axis=(0, 1, 2)).sum() >= C.MIN_CELL_USERS}

        def per_class(frame: pl.DataFrame, k: int) -> pl.DataFrame:
            return frame.filter(pl.col("class") == k)

        def quantiles(frame: pl.DataFrame, k: int) -> dict:
            part = per_class(frame, k)
            cumulative = np.cumsum(part["n"].to_numpy())
            return {
                label: int(part["people"][int(np.searchsorted(cumulative, q * cumulative[-1]))])
                for label, q in (("p25", 0.25), ("median", 0.5), ("p75", 0.75))
            }

        def concentration(frame: pl.DataFrame, k: int) -> tuple[float, int]:
            per_cell = np.sort(per_class(frame, k)["n"].to_numpy())[::-1]
            return float(per_cell[:100].sum() / per_cell.sum()), int(np.searchsorted(np.cumsum(per_cell), per_cell.sum() / 2) + 1)

        def filled_share(name: str, k: int) -> float:
            part = pl.concat(acc[name]).filter(pl.col("class") == k)
            return float(part["filled"].sum() / part["n"].sum())

        def baseline(group: int) -> dict:
            frame = base.filter(pl.col("group") == group)
            n_users = users if group == ALL_USERS else int(has_partner[group].sum())
            return {"users": C.censor_users(n_users, users)} | describe_time(frame, "n", allowed_routines(seen_base, group))

        recast_numbers = json.loads((C.RESULTS / "numbers.json").read_text())["recast"]["partners_per_user"]
        summary = {}
        top = max(users // 100, 1)
        for k, name in enumerate(C.CLASS_NAMES):
            mask = classes == k
            col = np.sort(counts[name].to_numpy())
            have = col[col > 0]
            person_k = per_class(routine, k)
            sides_k = per_class(sides, k)
            context_k = per_class(context_person, k)
            pair_context_k = per_class(context_pair, k)
            allowed = allowed_routines(seen_routine, k)
            top100_person, half_person = concentration(cell_person, k)
            top100_pair, half_pair = concentration(cell_pair, k)
            summary[name] = describe_time(person_k, "n", allowed) | {
                "person_half_hours": int(person_k["n"].sum()),
                "context_share": shares(context_k, "context", "n", CONTEXT_LABELS),
                "share_of_person_half_hours_on_a_filled_bin": filled_share("filled_person", k),
                "share_of_pair_half_hours_with_a_filled_side": filled_share("filled_pair", k),
                "baseline_users_with_this_class": baseline(k),
                "users_with_at_least_one": C.censor_users(have.size, users),
                "partner_counts_by_p_rnd": recast_numbers[name]["by_p_rnd"],
                "share_of_partner_links_held_by_top_1pct_users": float(col[-top:].sum() / col.sum()),
                "pairs": int(mask.sum()),
                "meeting_days_median": float(np.median(pair_days[mask])),
                "meeting_days_mean": float(pair_days[mask].mean()),
                "meeting_hours_median": float(np.median(pair_bins[mask]) * 0.5),
                "meeting_hours_mean": float(pair_bins[mask].mean() * 0.5),
                "meeting_hours_per_meeting_day": float(pair_bins[mask].sum() * 0.5 / pair_days[mask].sum()),
                "pair_weighted": {
                    "pair_half_hours": int(pair_context_k["n"].sum()),
                    "context_share_of_pair_half_hours": shares(pair_context_k, "context", "n", CONTEXT_LABELS),
                    "routine_share_of_pair_half_hour_sides": shares(sides_k, "routine", "n", ROUTINE, allowed),
                    "share_of_pair_half_hours_on_non_working_days": float(
                        pair_context_k.filter(~pl.col("working_day"))["n"].sum() / pair_context_k["n"].sum()
                    ),
                },
                "crowding": {
                    "people_in_cell_per_person_half_hour": quantiles(occupancy_person, k),
                    "people_in_cell_per_pair_half_hour": quantiles(occupancy_pair, k),
                    "share_of_person_half_hours_in_busiest_100_cells": top100_person,
                    "cells_holding_half_of_person_half_hours": half_person,
                    "share_of_pair_half_hours_in_busiest_100_cells": top100_pair,
                    "cells_holding_half_of_pair_half_hours": half_pair,
                },
            }
        C.update_numbers(
            "meetings",
            {
                "p_rnd": C.P_RND,
                "unit": "person half hours unless the key says pair",
                "baseline_is": "stay time that can create contacts",
                "total_pair_half_hours": int(pair_bins.astype(np.int64).sum()),
                "by_class": summary,
                "baseline_all_users": baseline(ALL_USERS),
                "rows_withheld_fewer_than_10_users": withheld,
            },
        )


if __name__ == "__main__":
    main()
