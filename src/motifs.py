"""Daily mobility motifs (fastmob) with nodes annotated by the ties met there.

fastmob returns one motif_id per user-day and no node -> place mapping, so the
mapping is rebuilt here and checked against fastmob's motif_id on every
user-day. Home is node 0.

Node annotation: the place's role (home / work / other) and the strongest
RECAST class the user was co-present with at that place that day
(friend > bridge > acquaintance > none; Random contacts count as none).

Visits are cut at midnight: fastmob files a stay under its start date only.

Only stops count as places: a visit must last at least MIN_DWELL_MIN (two
consecutive bins), flagged with fastmob's create_activity_flag. Without this,
every cell crossed on the way somewhere becomes a node and most days exceed the
kernel's six-node limit (reported as the "all_cells" subset).

Shares are over ALL observed user-days. Days without a motif are kept as
NO_STOP / NO_HOME_STOP; shares conditional on having a motif are labelled so.
Only about half of friend co-presence falls at a place that is a motif node,
because the other half is at cells visited for under an hour.
"""

from __future__ import annotations

import gc
from itertools import permutations

import polars as pl
from fastmob import Locations, Staypoints
from fastmob import motif_distribution

import common as C
import fm

CHUNK_USERS = 20_000
WELL_OBSERVED_BINS = 24
MIN_DWELL_MIN = 60
NO_STOP, NO_HOME_STOP = -2, -3  # user-days without a motif
ROLES = ["home", "work", "other"]
TIES = ["none", "friend", "bridge", "acquaintance"]
HOUR_BANDS = ["night_00_06", "morning_06_11", "midday_11_17", "evening_17_24"]
KEY = ["uid", "d"]


def labelled_user_locations() -> Locations:
    places = pl.read_parquet(C.WORK / "places.parquet")
    table = pl.DataFrame(fm.user_locations().df).join(places, on=["uid", "location_id"], how="left", maintain_order="left")
    return Locations(table, uid_col="uid", scope="user", scheme="external")


def day_visits(pings: pl.DataFrame) -> pl.DataFrame:
    """Runs of the same cell within one calendar day."""
    new = (
        (pl.col("uid") != pl.col("uid").shift())
        | (pl.col("d") != pl.col("d").shift())
        | (pl.col("location_id") != pl.col("location_id").shift())
        | (pl.col("t") != pl.col("t").shift() + 1)
    ).fill_null(True)
    return (
        pings.with_columns(visit=new.cum_sum())
        .group_by("visit", maintain_order=True)
        .agg(pl.col("uid").first(), pl.col("d").first(), pl.col("location_id").first(), pl.col("t").first(), pl.len().alias("n"))
        .drop("visit")
    )


def stops_only(visits: pl.DataFrame) -> pl.DataFrame:
    origin = pl.lit(C.EPOCH).str.to_datetime(time_unit="us")
    timed = visits.with_columns(
        started_at=origin
        + pl.duration(minutes=(pl.col("d").cast(pl.Int64) * C.BINS_PER_DAY + pl.col("t")) * C.BIN_MIN, time_unit="us")
    ).with_columns(finished_at=pl.col("started_at") + pl.duration(minutes=pl.col("n").cast(pl.Int64) * C.BIN_MIN, time_unit="us"))
    flagged = pl.DataFrame(Staypoints(timed, uid_col="uid").create_activity_flag(time_threshold_min=MIN_DWELL_MIN).df)
    return flagged.filter(pl.col("activity")).select(visits.columns)


def fastmob_motifs(visits: pl.DataFrame, locations: Locations) -> pl.DataFrame:
    origin = pl.lit(C.EPOCH).str.to_datetime(time_unit="us")
    start = origin + pl.duration(
        minutes=(pl.col("d").cast(pl.Int64) * C.BINS_PER_DAY + pl.col("t")) * C.BIN_MIN, time_unit="us"
    )
    stays = visits.select(
        "uid", "location_id", started_at=start,
        finished_at=start + pl.duration(minutes=pl.col("n").cast(pl.Int64) * C.BIN_MIN, time_unit="us"),
    )
    out = Staypoints(stays, uid_col="uid").generate_daily_motifs(locations)
    return pl.DataFrame(out).with_columns(
        d=(pl.col("date") - pl.lit(C.EPOCH).str.to_date()).dt.total_days().cast(pl.UInt8)
    ).select("uid", "d", "motif_id")


def node_graphs(visits: pl.DataFrame, home: pl.DataFrame):
    """Per user-day: nodes (home first, then order of first visit) and directed edges.

    The walk is home -> the day's cells -> home with consecutive repeats removed,
    which is what fastmob builds when each user has a single home cell.
    """
    # fastmob drops every day of a user whose input visits never include the home cell
    anchored = visits.join(home, on="uid").filter(pl.col("location_id") == pl.col("home")).select("uid").unique()
    visits = visits.join(home.join(anchored, on="uid", how="semi"), on="uid").sort("uid", "d", "t").with_row_index("i")
    keys = visits.select(*KEY, "home").unique(maintain_order=True)
    walk = pl.concat(
        [
            keys.select(*KEY, location_id="home", pos=pl.lit(-1, dtype=pl.Int64)),
            visits.select(*KEY, "location_id", pos=pl.col("i").cast(pl.Int64)),
            keys.select(*KEY, location_id="home", pos=pl.lit(2**62, dtype=pl.Int64)),
        ]
    ).sort(*KEY, "pos")
    same = (
        (pl.col("uid") == pl.col("uid").shift())
        & (pl.col("d") == pl.col("d").shift())
        & (pl.col("location_id") == pl.col("location_id").shift())
    ).fill_null(False)
    walk = walk.filter(~same)
    nodes = (
        walk.group_by(*KEY, "location_id").agg(first=pl.col("pos").min())
        .sort(*KEY, "first")
        .with_columns(node=pl.int_range(pl.len()).over(*KEY).cast(pl.UInt32))
    )
    walk = walk.join(nodes.select(*KEY, "location_id", "node"), on=[*KEY, "location_id"], how="left").sort(*KEY, "pos")
    edges = (
        walk.with_columns(to=pl.col("node").shift(-1).over(*KEY))
        .drop_nulls("to")
        .select(*KEY, "node", "to")
        .unique()
    )
    return nodes.drop("first"), edges


def canonical(n: int, edges: list[tuple[int, int]], attrs: tuple):
    """Relabel nodes 1..n-1: largest adjacency mask (fastmob's rule), then smallest labels."""
    best = None
    for rest in permutations(range(1, n)):
        perm = (0, *rest)  # old -> new
        mask = 0
        for i, j in edges:
            mask |= 1 << (n * n - 1 - (perm[i] * n + perm[j]))
        relabelled = [None] * n
        for old, new in enumerate(perm):
            relabelled[new] = attrs[old]
        key = (-mask, tuple(relabelled))
        if best is None or key < best[0]:
            best = (key, mask, tuple(relabelled), perm)
    return (n << 36) | best[1], best[2], best[3]


def describe_motif(motif_id: int) -> str:
    if motif_id == NO_STOP:
        return "no stop observed that day"
    if motif_id == NO_HOME_STOP:
        return "no motif: no stop at home in the whole period"
    return edge_text(motif_id) if motif_id >= 0 else "more than 6 places"


def edge_text(motif_id: int) -> str:
    n = motif_id >> 36
    return ";".join(f"{i}>{j}" for i in range(n) for j in range(n) if motif_id >> (n * n - 1 - (i * n + j)) & 1)


def annotate(visits, pings, meetings, home, places, cache):
    """One row per user-day with the canonical annotated pattern, plus node-level timing."""
    nodes, edges = node_graphs(visits, home)
    ties = (
        pings.join(meetings, on=["uid", "d", "t"])
        .group_by(*KEY, "location_id")
        .agg(pl.col("mask").bitwise_or())
    )
    nodes = (
        nodes.join(places, on=["uid", "location_id"], how="left")
        .join(ties, on=[*KEY, "location_id"], how="left")
        .with_columns(
            role=pl.col("purpose").replace_strict(dict(zip(ROLES, range(3))), return_dtype=pl.UInt8),
            tie=pl.when(pl.col("mask") & 1 > 0).then(1).when(pl.col("mask") & 2 > 0).then(2)
            .when(pl.col("mask") & 4 > 0).then(3).otherwise(0).cast(pl.UInt8),
        )
    )
    assert nodes["role"].null_count() == 0
    nodes = nodes.with_columns(attr=pl.col("role") * 4 + pl.col("tie")).sort(*KEY, "node")
    per_day = nodes.group_by(*KEY, maintain_order=True).agg(n=pl.len(), attrs="attr")
    codes = (
        edges.with_columns(code=pl.col("node") * 100 + pl.col("to"))
        .group_by(*KEY).agg(edges=pl.col("code").sort())
    )
    per_day = per_day.join(codes, on=KEY, how="left", maintain_order="left").with_columns(
        pl.col("edges").fill_null([])
    )
    small = per_day.filter(pl.col("n") <= 6)
    signatures = small.select("n", "attrs", "edges").unique(maintain_order=True)
    rows = []
    for n, attrs, es in signatures.iter_rows():
        key = (n, tuple(attrs), tuple(es))
        if key not in cache:
            motif_id, labels, perm = canonical(n, [(c // 100, c % 100) for c in es], tuple(attrs))
            cache[key] = (motif_id, ".".join(map(str, labels)), list(perm))
        rows.append(cache[key])
    signatures = signatures.with_columns(
        motif_id=pl.Series([r[0] for r in rows], dtype=pl.Int64),
        labels=pl.Series([r[1] for r in rows], dtype=pl.String),
        perm=pl.Series([r[2] for r in rows], dtype=pl.List(pl.UInt32)),
    )
    small = small.join(signatures, on=["n", "attrs", "edges"], how="left")
    days = pl.concat(
        [
            small.select(*KEY, "n", "motif_id", "labels"),
            per_day.filter(pl.col("n") > 6).select(*KEY, "n", motif_id=pl.lit(-1, dtype=pl.Int64), labels=pl.lit(None, dtype=pl.String)),
        ]
    )

    # When were friends / bridges met at each canonical node?
    node_map = (
        small.select(*KEY, "motif_id", "labels", "perm")
        .with_columns(node=pl.int_ranges(0, pl.col("perm").list.len()).cast(pl.List(pl.UInt32)))
        .explode("node", "perm")
        .join(nodes.select(*KEY, "node", "location_id"), on=[*KEY, "node"])
        .select(*KEY, "motif_id", "labels", "location_id", canonical_node="perm")
    )
    timing = (
        pings.join(meetings, on=["uid", "d", "t"])
        .filter(pl.col("mask") & 3 > 0)
        .with_columns(band=pl.when(pl.col("t") < 12).then(0).when(pl.col("t") < 22).then(1).when(pl.col("t") < 34).then(2).otherwise(3))
        .join(node_map, on=[*KEY, "location_id"])
        .with_columns(tie=pl.when(pl.col("mask") & 1 > 0).then(pl.lit("friend")).otherwise(pl.lit("bridge")))
        .select(*KEY, "motif_id", "labels", "canonical_node", "tie", "band", "routine")
        .unique()
    )
    # chunks hold disjoint users, so the distinct-user counts can be added up
    timing = timing.group_by("motif_id", "labels", "canonical_node", "tie", "band", "routine").agg(
        user_days=pl.len(), users=pl.col("uid").n_unique()
    )
    return days, timing


def main() -> None:
    C.ensure_dirs()
    with C.Stage("inputs"):
        locations = labelled_user_locations()
        places = pl.read_parquet(C.WORK / "places.parquet")
        home = places.filter(pl.col("purpose") == "home").select("uid", home="location_id")
        person = pl.read_parquet(C.WORK / "person_bins.parquet", columns=["uid", "d", "t", "location_id", "routine"])
        meetings = pl.read_parquet(C.WORK / "person_meetings.parquet")
        max_uid = person["uid"].max()

    cache: dict = {}
    all_days, all_timing, raw_motifs = [], [], []
    coverage = {"friend_person_bins": 0, "friend_person_bins_at_a_node": 0}
    with C.Stage("fastmob daily motifs + annotation"):
        for low in range(0, max_uid + 1, CHUNK_USERS):
            in_chunk = pl.col("uid").is_between(low, low + CHUNK_USERS - 1)
            pings = person.filter(in_chunk)
            every_visit = day_visits(pings)
            raw_motifs.append(fastmob_motifs(every_visit, locations).select("uid", "motif_id"))
            visits = stops_only(every_visit)
            library = fastmob_motifs(visits, locations)
            days, timing = annotate(visits, pings, meetings.filter(in_chunk), home, places, cache)
            check = library.join(days.select("uid", "d", "motif_id", "labels", "n"), on=KEY, how="full", suffix="_rebuilt")
            assert check.filter(pl.col("motif_id").ne_missing(pl.col("motif_id_rebuilt"))).height == 0, "motif_id mismatch with fastmob"
            stop_days = visits.select(KEY).unique().with_columns(has_stop=pl.lit(True))
            observed = pings.group_by(KEY).agg(bins=pl.len())
            friend_day = (
                meetings.filter(in_chunk).group_by(KEY).agg(
                    met_friend=(pl.col("mask") & 1 > 0).any(), met_bridge=(pl.col("mask") & 2 > 0).any()
                )
            )
            all_days.append(
                observed.join(days, on=KEY, how="left").join(stop_days, on=KEY, how="left").join(friend_day, on=KEY, how="left")
                .with_columns(
                    pl.col("met_friend", "met_bridge").fill_null(False),
                    motif_id=pl.coalesce(
                        "motif_id", pl.when(pl.col("has_stop")).then(NO_HOME_STOP).otherwise(NO_STOP).cast(pl.Int64)
                    ),
                )
                .sort(KEY)
            )
            all_timing.append(timing)
            # how much of the co-presence with friends happens at a place that is a motif node
            friend_bins = pings.join(meetings.filter(in_chunk & (pl.col("mask") & 1 > 0)), on=["uid", "d", "t"])
            nodes, _ = node_graphs(visits, home)
            coverage["friend_person_bins"] += friend_bins.height
            coverage["friend_person_bins_at_a_node"] += friend_bins.join(nodes, on=[*KEY, "location_id"], how="semi").height
            gc.collect()

    with C.Stage("aggregates"):
        flags = pl.read_parquet(C.WORK / "days.parquet").with_columns(pl.col("d").cast(pl.UInt8))
        days = pl.concat(all_days).join(flags, on="d", how="left").with_columns(
            well_observed=pl.col("bins") >= WELL_OBSERVED_BINS
        )
        counts = pl.read_parquet(C.WORK / "user_class_counts.parquet").select("uid", has_friend=pl.col("Friends") > 0)
        days = days.join(counts, on="uid", how="left")

        # Plain motifs, with fastmob's motif_distribution, over several subsets of all observed user-days.
        subsets = {
            "all": pl.lit(True),
            "well_observed": pl.col("well_observed"),
            "working_day": pl.col("working_day"),
            "non_working_day": ~pl.col("working_day"),
            "friend_met": pl.col("met_friend"),
            "user_has_friend_but_not_met": pl.col("has_friend") & ~pl.col("met_friend"),
            "user_has_no_friend": ~pl.col("has_friend"),
            "well_observed_friend_met": pl.col("well_observed") & pl.col("met_friend"),
            "well_observed_friend_not_met": pl.col("well_observed") & pl.col("has_friend") & ~pl.col("met_friend"),
        }
        tables = []
        for name, condition in subsets.items():
            sub = days.filter(condition)
            if sub.height == 0:
                continue
            dist = pl.DataFrame(motif_distribution(sub.select("motif_id")))
            users = sub.group_by("motif_id").agg(users=pl.col("uid").n_unique())
            tables.append(dist.join(users, on="motif_id").with_columns(subset=pl.lit(name)))
        raw = pl.concat(raw_motifs)
        tables.append(
            pl.DataFrame(motif_distribution(raw.select("motif_id")))
            .join(raw.group_by("motif_id").agg(users=pl.col("uid").n_unique()), on="motif_id")
            .with_columns(subset=pl.lit("all_cells_no_dwell_filter"))
        )
        dist = pl.concat(tables, how="diagonal")
        # percentage is of all rows of the subset; the second column conditions on having a motif
        with_motif = dist.filter(pl.col("motif_id") >= -1).group_by("subset").agg(motif_days=pl.col("count").sum())
        dist = dist.join(with_motif, on="subset", how="left").with_columns(
            percentage_of_user_days_with_a_motif=pl.when(pl.col("motif_id") >= -1).then(pl.col("count") * 100 / pl.col("motif_days")),
        )
        dist = dist.filter(pl.col("users") >= C.MIN_CELL_USERS).with_columns(
            nodes=pl.when(pl.col("motif_id") >= 0).then(pl.col("motif_id") // 2**36),
            edges=pl.col("motif_id").map_elements(describe_motif, return_dtype=pl.String),
        ).sort(["subset", "count", "motif_id"], descending=[False, True, False])
        C.write_csv(
            dist.select("subset", "motif_id", "nodes", "edges", "count",
                        pl.col("percentage").alias("percentage_of_all_observed_user_days"),
                        "percentage_of_user_days_with_a_motif", "users"),
            "motif_distribution.csv",
        )

        # Annotated patterns.
        small = days.filter(pl.col("motif_id") >= 0)  # NB: -1 (> 6 places) has no pattern
        pattern = (
            small.group_by("motif_id", "labels")
            .agg(user_days=pl.len(), users=pl.col("uid").n_unique(),
                 working_day_user_days=pl.col("working_day").sum(), well_observed_user_days=pl.col("well_observed").sum())
            .sort(["user_days", "motif_id", "labels"], descending=[True, False, False])
        )
        total = days.height
        total_with_motif = days.filter(pl.col("motif_id") >= -1).height
        published = pattern.filter(pl.col("users") >= C.MIN_CELL_USERS).with_row_index("pattern_id", offset=1)
        decode = lambda text, f: "|".join(f(int(x)) for x in text.split("."))
        published = published.with_columns(
            nodes=pl.col("motif_id") // 2**36,
            edges=pl.col("motif_id").map_elements(edge_text, return_dtype=pl.String),
            node_roles=pl.col("labels").map_elements(lambda s: decode(s, lambda a: ROLES[a // 4]), return_dtype=pl.String),
            node_ties=pl.col("labels").map_elements(lambda s: decode(s, lambda a: TIES[a % 4]), return_dtype=pl.String),
            share_of_all_observed_user_days=pl.col("user_days") / total,
            share_of_user_days_with_a_motif=pl.col("user_days") / total_with_motif,
            working_day_fraction=pl.col("working_day_user_days") / pl.col("user_days"),
            well_observed_fraction=pl.col("well_observed_user_days") / pl.col("user_days"),
        )
        C.write_csv(
            published.select("pattern_id", "motif_id", "nodes", "edges", "node_roles", "node_ties", "user_days", "users",
                             "share_of_all_observed_user_days", "share_of_user_days_with_a_motif",
                             "working_day_fraction", "well_observed_fraction"),
            "motif_social_patterns.csv",
        )
        timing = (
            pl.concat(all_timing).group_by("motif_id", "labels", "canonical_node", "tie", "band", "routine")
            .agg(pl.col("user_days").sum(), pl.col("users").sum())
            .join(published.select("pattern_id", "motif_id", "labels"), on=["motif_id", "labels"])
            .filter((pl.col("pattern_id") <= 100) & (pl.col("users") >= C.MIN_CELL_USERS))
        )
        from routine import ROUTINE

        C.write_csv(
            timing.select(
                "pattern_id", "canonical_node", "tie",
                hour_band=pl.col("band").replace_strict(dict(enumerate(HOUR_BANDS)), return_dtype=pl.String),
                routine=pl.col("routine").replace_strict(dict(enumerate(ROUTINE)), return_dtype=pl.String),
                user_days="user_days",
                users="users",
            ).sort("pattern_id", "canonical_node", "tie", "hour_band", "routine"),
            "motif_social_timing.csv",
        )
        with_tie = published.filter(pl.col("node_ties").str.contains("friend")).head(6)
        C.write_csv(
            with_tie.select("pattern_id", "motif_id", "nodes", "edges", "node_roles", "node_ties", "user_days", "users",
                            "share_of_all_observed_user_days", "share_of_user_days_with_a_motif"),
            "motif_examples.csv",
        )

        def share(frame, condition):
            return float(frame.select(condition.mean()).item()) if frame.height else None

        def plain(frame):
            motif = frame.filter(pl.col("motif_id") >= -1)
            out = {"all_observed_user_days": frame.height, "user_days_with_a_motif": motif.height}
            for label, base in (("of_all_observed_user_days", frame), ("of_user_days_with_a_motif", motif)):
                out[label] = {
                    "share_no_stop_observed": share(base, pl.col("motif_id") == NO_STOP),
                    "share_no_home_stop_in_period": share(base, pl.col("motif_id") == NO_HOME_STOP),
                    "share_more_than_6_places": share(base, pl.col("motif_id") == -1),
                    "share_home_only": share(base, (pl.col("motif_id") >= 0) & (pl.col("n") == 1)),
                    "share_two_places": share(base, (pl.col("motif_id") >= 0) & (pl.col("n") == 2)),
                    "share_three_places": share(base, (pl.col("motif_id") >= 0) & (pl.col("n") == 3)),
                }
            return out

        with_motif_days = days.filter(pl.col("motif_id") >= -1)
        has_friends = days.filter(pl.col("has_friend"))
        C.update_numbers(
            "motifs",
            {
                "p_rnd": C.P_RND,
                "users_without_home_cell": C.censor(places["uid"].n_unique() - home.height),
                "users_without_any_motif": C.censor(places["uid"].n_unique() - with_motif_days["uid"].n_unique()),
                "rebuilt_motif_ids_match_fastmob": True,
                "min_dwell_minutes": MIN_DWELL_MIN,
                "all_observed_user_days": total,
                "user_days_with_a_motif": total_with_motif,
                "all_cells_user_days": raw.height,
                "all_cells_share_more_than_6_places": float((raw["motif_id"] == -1).mean()),
                "friend_copresence_share_at_motif_nodes": coverage["friend_person_bins_at_a_node"] / coverage["friend_person_bins"],
                "subsets": {name: plain(days.filter(c)) for name, c in subsets.items()},
                "share_of_all_observed_user_days_meeting_a_friend": share(days, pl.col("met_friend")),
                "share_of_all_observed_user_days_meeting_a_friend_among_users_with_friends": share(has_friends, pl.col("met_friend")),
                "share_of_all_observed_user_days_meeting_a_bridge": share(days, pl.col("met_bridge")),
                "share_of_user_days_with_a_motif_meeting_a_friend": share(with_motif_days, pl.col("met_friend")),
                "annotated_patterns_published": published.height,
                "share_of_all_observed_user_days_in_withheld_rare_patterns": float(
                    pattern.filter(pl.col("users") < C.MIN_CELL_USERS)["user_days"].sum() / total
                ),
            },
        )


if __name__ == "__main__":
    main()
