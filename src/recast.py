"""RECAST on global 500 m cells: classes, thresholds, null distributions, graph statistics."""

from __future__ import annotations

import gc

import numpy as np
import polars as pl
from fastmob import _core
from fastmob.social import (
    NetworkGraph,
    clustering_coefficients,
    recast_from_staypoints,
    t_rnd,
    temporal_graph_from_staypoints,
    topological_overlap,
)

import common as C
import fm

# Clustering is the slowest diagnostic and the robustness run does not need it.
CLUSTERING = C.CROWD_CAP is None
CHECKPOINT_DAYS = (1, 7, 14, 28, 56, 74)
PARTNER_BANDS = {"0": (0, 0), "1-4": (1, 4), "5-19": (5, 19), "20-99": (20, 99), "100-499": (100, 499), "500+": (500, 10**9)}
OVERLAP_GRID = np.concatenate(([0.0], np.logspace(-5, 0, 251)))


def aggregate(offsets, edge_from, edge_to):
    """Aggregate daily event graphs into (from, to, persistence).

    fastmob has no public call for this on an existing temporal graph (random
    replicas included); this is the kernel behind co_presence_graph_from_staypoints.
    """
    f, t, p = _core.recast_aggregate_event_graphs(offsets, edge_from, edge_to)
    return np.asarray(f), np.asarray(t), np.asarray(p)


def graph_stats(node_count: int, f: np.ndarray, t: np.ndarray, *, clustering: bool = True) -> dict:
    degree = np.bincount(f, minlength=node_count) + np.bincount(t, minlength=node_count)
    out = {
        "edges": int(f.size),
        "nodes_with_edges": int((degree > 0).sum()),
        "mean_degree": float(2 * f.size / node_count),
        "median_degree": float(np.median(degree)),
    }
    if 0 < node_count - out["nodes_with_edges"] < C.MIN_CELL_USERS:
        out["nodes_with_edges"] = None  # would single out a handful of users
    if clustering:
        out["mean_clustering"] = float(clustering_coefficients(NetworkGraph(node_count, f, t)).mean())
    return out


def temporal_stats(graph, node_count: int, series: str):
    """Per-day graph statistics and cumulative-graph statistics at checkpoints."""
    day_of_step = [d for d in range(graph.time_steps + len(C.EXCLUDED_DAYS)) if d not in C.EXCLUDED_DAYS]
    offsets = np.asarray(graph.edge_offsets)
    edge_from = np.asarray(graph.edge_from)
    edge_to = np.asarray(graph.edge_to)
    daily, cumulative = [], []
    for d in range(graph.time_steps):
        lo, hi = offsets[d], offsets[d + 1]
        daily.append({"series": series, "d": day_of_step[d]} | graph_stats(node_count, edge_from[lo:hi], edge_to[lo:hi], clustering=CLUSTERING))
    for days in CHECKPOINT_DAYS:
        if days > graph.time_steps:
            continue
        end = int(offsets[days])
        f, t, _ = aggregate(graph.edge_offsets.slice(0, days + 1), graph.edge_from.slice(0, end), graph.edge_to.slice(0, end))
        cumulative.append({"series": series, "days": days} | graph_stats(node_count, f, t, clustering=CLUSTERING))
        del f, t
        gc.collect()
    return daily, cumulative


def threshold_index(total: int, p: float) -> int:
    """The quantile rule of fastmob's kernel: sorted[ceil(n(1-p)) - 1]."""
    return min(max(int(np.ceil(total * (1.0 - p))) - 1, 0), total - 1)


def class_codes(persistence, overlap, p_thr, o_thr) -> np.ndarray:
    high_p, high_o = persistence > p_thr, overlap > o_thr
    # 0 Friends, 1 Bridges, 2 Acquaintances, 3 Random (RecastClass)
    return np.where(high_p, np.where(high_o, 0, 1), np.where(high_o, 2, 3)).astype(np.uint8)


def per_user_counts(node_count, f, t, codes) -> np.ndarray:
    """Matrix (user, class) of partner counts, users with none included."""
    out = np.zeros((node_count, 4), dtype=np.int64)
    for k in range(4):
        mask = codes == k
        out[:, k] = np.bincount(f[mask], minlength=node_count) + np.bincount(t[mask], minlength=node_count)
    return out


def describe_partners(col: np.ndarray) -> dict:
    """Distribution of partners per user, zeros included. No maximum: that is one person."""
    have = col[col > 0]
    return {
        "distribution_share_of_users": C.merge_band_shares(
            {k: float(((col >= lo) & (col <= hi)).mean()) for k, (lo, hi) in PARTNER_BANDS.items()}, col.size
        ),
        "users_with_zero": C.censor(int((col == 0).sum())),
        "share_with_zero": float((col == 0).mean()) if not 0 < (col == 0).sum() < C.MIN_CELL_USERS else None,
        "users_with_at_least_one": C.censor_users(have.size, col.size),
        "p25": float(np.quantile(col, 0.25)),
        "median": float(np.median(col)),
        "p75": float(np.quantile(col, 0.75)),
        "p90": float(np.quantile(col, 0.90)),
        "p99": float(np.quantile(col, 0.99)),
        "median_among_users_with_at_least_one": float(np.median(have)) if have.size >= C.MIN_CELL_USERS else None,
        "mean": float(col.mean()),
    }


def band_columns(shares: dict) -> dict:
    """Wide CSV columns; bands that had to be merged are left empty and listed apart."""
    merged = {k: v for k, v in shares.items() if k not in PARTNER_BANDS}
    return {f"share_users_{band}": shares.get(band) for band in PARTNER_BANDS} | {
        "merged_bands": ";".join(merged) or None,
        "merged_shares": ";".join(f"{v:.8f}" for v in merged.values()) or None,
    }


def main() -> None:
    C.ensure_dirs()
    with C.Stage("fastmob inputs"):
        staypoints = fm.merged_staypoints()
        locations = fm.global_locations()
        n_users = pl.read_parquet(C.WORK / "pings.parquet", columns=["uid"])["uid"].n_unique()

    with C.Stage("recast_from_staypoints"):
        result = recast_from_staypoints(
            staypoints,
            locations,
            min_minutes_for_encounter=C.MIN_ENCOUNTER_MIN,
            p_rnd=C.P_RND,
            random_replicates=C.REPLICAS,
            seed=C.SEED,
        )
        # Node ids are the sorted uids, so uid == dense index for this dataset.
        edge_a = result.source_users.to_numpy().astype(np.uint32)
        edge_b = result.target_users.to_numpy().astype(np.uint32)
        persistence = result.edge_persistence.to_numpy()
        overlap = result.topological_overlap.to_numpy()
        classes = result.classes.to_numpy()
        time_steps = result.time_steps
        library_thresholds = (result.persistence_threshold, result.overlap_threshold)
        del result
        gc.collect()
    # Users without any stay are not RECAST nodes; they still count, with zero partners.
    node_count = n_users
    assert int(max(edge_a.max(), edge_b.max())) < n_users, "uids must be 0..n-1"
    assert np.array_equal(class_codes(persistence, overlap, *library_thresholds), classes)
    meeting_days = np.rint(persistence.astype(np.float64) * time_steps).astype(np.uint8)
    pl.DataFrame(
        {"a": edge_a, "b": edge_b, "days": meeting_days, "overlap": overlap, "class": classes}
    ).write_parquet(C.WORK / "edges.parquet")

    with C.Stage("event graphs"):
        graph = temporal_graph_from_staypoints(staypoints, locations, min_minutes_for_encounter=C.MIN_ENCOUNTER_MIN)
        assert graph.node_count <= node_count and graph.time_steps == time_steps
        del staypoints, locations
        gc.collect()

    with C.Stage("daily and cumulative statistics (observed)"):
        daily, cumulative = temporal_stats(graph, node_count, "observed")
        edge_day_instances = len(graph.edge_from)

    with C.Stage("t_rnd replicas"):
        replicas = t_rnd(graph, random_replicates=C.REPLICAS, seed=C.SEED)
        nodes_with_stays = graph.node_count
        del graph
        gc.collect()

    null_days = np.zeros(time_steps + 1, dtype=np.int64)  # edges by number of days
    null_overlaps, null_graph_rows = [], []
    for i in range(len(replicas)):
        with C.Stage(f"null replica {i}"):
            replica = replicas[i]
            if i == 0:
                d_rows, c_rows = temporal_stats(replica, node_count, "random_replica_0")
                daily += d_rows
                cumulative += c_rows
            f, t, p = aggregate(replica.edge_offsets, replica.edge_from, replica.edge_to)
            null_days += np.bincount(np.rint(p * time_steps).astype(np.int64), minlength=time_steps + 1)
            del p
            null_graph_rows.append(graph_stats(node_count, f, t, clustering=False))
            null_overlaps.append(topological_overlap(NetworkGraph(node_count, f, t)))
            del f, t, replica
            replicas[i] = None
            gc.collect()

    with C.Stage("thresholds and tables"):
        null_overlap = np.concatenate(null_overlaps)
        del null_overlaps
        null_overlap.sort()
        total = null_overlap.size
        assert total == null_days.sum()
        cum_days = np.cumsum(null_days)
        thresholds = {}
        for p in C.P_SENSITIVITY:
            rank = threshold_index(total, p)
            days_thr = int(np.searchsorted(cum_days, rank + 1))
            thresholds[p] = (float(np.float32(days_thr / time_steps)), float(null_overlap[rank]), days_thr)
        # Our null reconstruction must reproduce the library's thresholds exactly.
        assert np.float32(thresholds[C.P_RND][0]) == np.float32(library_thresholds[0]), (thresholds, library_thresholds)
        assert np.float32(thresholds[C.P_RND][1]) == np.float32(library_thresholds[1]), (thresholds, library_thresholds)

        sensitivity, histogram_rows = [], []
        by_p = {name: {} for name in C.CLASS_NAMES}
        no_tie_by_p = {}
        for p in C.P_SENSITIVITY:
            days_thr, o_thr = thresholds[p][2], thresholds[p][1]
            codes = class_codes(persistence, overlap, library_thresholds[0] if p == C.P_RND else thresholds[p][0], o_thr)
            if p == C.P_RND:
                assert np.array_equal(codes, classes)
            counts = per_user_counts(node_count, edge_a, edge_b, codes)
            no_tie_by_p[str(p)] = C.censor(int(((counts[:, 0] + counts[:, 1]) == 0).sum()))
            for k, name in enumerate(C.CLASS_NAMES):
                col = counts[:, k]
                described = describe_partners(col)
                edges = int((codes == k).sum())
                by_p[name][str(p)] = described | {"edges": edges, "edge_share": float((codes == k).mean())}
                row = {"p_rnd": p, "persistence_threshold_days": days_thr, "overlap_threshold": o_thr,
                       "class": name, "edges": edges, "edge_share": float((codes == k).mean())}
                row |= band_columns(described["distribution_share_of_users"])
                row |= {key: described[key] for key in ("p25", "median", "p75", "p90", "p99", "median_among_users_with_at_least_one", "mean")}
                sensitivity.append(row)
                if p == C.P_RND:
                    values, users = np.unique(col, return_counts=True)
                    bins = C.merge_bins(users, C.MIN_CELL_USERS)
                    for i, (lo, hi) in enumerate(bins):
                        histogram_rows.append(
                            {"class": name, "partners_low": int(values[lo]),
                             # the top bin is left open so the largest user is not shown
                             "partners_high": None if i == len(bins) - 1 else int(values[hi]),
                             "users": int(users[lo : hi + 1].sum())}
                        )
        C.write_csv(pl.DataFrame(sensitivity, infer_schema_length=None), "recast_sensitivity.csv")
        C.write_csv(pl.DataFrame(histogram_rows, infer_schema_length=None), "partners_per_user.csv")
        counts = per_user_counts(node_count, edge_a, edge_b, classes)
        pl.DataFrame({"uid": np.arange(node_count, dtype=np.uint32)} | {n: counts[:, k] for k, n in enumerate(C.CLASS_NAMES)}).write_parquet(
            C.WORK / "user_class_counts.parquet"
        )

        # Persistence: observed vs null, as edges per number of meeting days.
        obs_days = np.bincount(meeting_days, minlength=time_steps + 1)
        obs_ccdf = 1 - np.cumsum(obs_days) / obs_days.sum()
        null_ccdf = 1 - np.cumsum(null_days) / null_days.sum()
        rows = []
        for lo, hi in C.merge_bins(obs_days[1:], C.MIN_PAIRS):
            a, b = lo + 1, hi + 1
            rows.append(
                {"meeting_days_low": a, "meeting_days_high": b, "persistence_high": b / time_steps,
                 "observed_edges": int(obs_days[a : b + 1].sum()), "null_edges_pooled": int(null_days[a : b + 1].sum()),
                 # P(X > meeting_days_high), the side of the strict threshold rule
                 "observed_ccdf": float(obs_ccdf[b]), "null_ccdf": float(null_ccdf[b])}
            )
        C.write_csv(pl.DataFrame(rows), "ccdf_persistence.csv")
        sorted_obs = np.sort(overlap)
        grid = OVERLAP_GRID.astype(np.float32)
        tail = sorted_obs.size - np.searchsorted(sorted_obs, grid, side="right")
        C.write_csv(
            pl.DataFrame(
                {
                    "overlap": OVERLAP_GRID,
                    # empty where fewer than MIN_PAIRS pairs lie above the point
                    "observed_ccdf": [float(v) / sorted_obs.size if v >= C.MIN_PAIRS else None for v in tail],
                    "null_ccdf": 1 - np.searchsorted(null_overlap, grid, side="right") / total,
                }
            ),
            "ccdf_overlap.csv",
        )
        del sorted_obs

        # Joint distribution for the 2x2 class diagram.
        obins = np.concatenate(([0.0], np.logspace(-4, 0, 41)))
        oidx = np.clip(np.searchsorted(obins, overlap, side="right") - 1, 0, len(obins) - 2)
        flat = np.bincount(meeting_days.astype(np.int64) * (len(obins) - 1) + oidx, minlength=(time_steps + 1) * (len(obins) - 1))
        nz = np.flatnonzero(flat >= C.MIN_PAIRS)
        withheld_joint = int(flat.sum() - flat[nz].sum())
        C.write_csv(
            pl.DataFrame(
                {
                    "meeting_days": nz // (len(obins) - 1),
                    "overlap_bin_low": obins[nz % (len(obins) - 1)],
                    "overlap_bin_high": obins[nz % (len(obins) - 1) + 1],
                    "edges": flat[nz],
                }
            ),
            "persistence_overlap_joint.csv",
        )
        C.write_csv(pl.DataFrame(daily), "daily_graph_stats.csv")
        C.write_csv(pl.DataFrame(cumulative), "cumulative_graph_stats.csv")

        qs = (0.25, 0.5, 0.75, 0.9, 0.99)
        by_class = {}
        for k, name in enumerate(C.CLASS_NAMES):
            m = classes == k
            d, o = meeting_days[m], overlap[m]
            by_class[name] = {
                "edges": int(m.sum()),
                "edges_by_p_rnd": {p: v["edges"] for p, v in by_p[name].items()},
                "meeting_days_mean": float(d.mean()),
                "meeting_days_quantiles": dict(zip(map(str, qs), np.quantile(d, qs).tolist())),
                "overlap_mean": float(o.mean()),
                "overlap_quantiles": dict(zip(map(str, qs), np.quantile(o, qs).astype(float).tolist())),
            }
        final = [c for c in cumulative if c["days"] == max(r["days"] for r in cumulative)]
        C.update_numbers(
            "recast",
            {
                "users": node_count,
                "users_without_any_stay": C.censor(node_count - nodes_with_stays),
                "time_steps_days": time_steps,
                "p_rnd": C.P_RND,
                "random_replicates": C.REPLICAS,
                "seed": C.SEED,
                "min_minutes_for_encounter": C.MIN_ENCOUNTER_MIN,
                "persistence_threshold": library_thresholds[0],
                "persistence_threshold_days": thresholds[C.P_RND][2],
                "friend_or_bridge_min_days": thresholds[C.P_RND][2] + 1,
                "overlap_threshold": library_thresholds[1],
                "observed_edges": int(edge_a.size),
                "observed_edge_day_instances": edge_day_instances,
                "null_edges_pooled": total,
                "mean_overlap_observed": float(overlap.mean()),
                "mean_overlap_null": float(null_overlap.mean()),
                "mean_meeting_days_observed": float(meeting_days.mean()),
                "mean_meeting_days_null": float((null_days * np.arange(null_days.size)).sum() / null_days.sum()),
                # distributions first; the means are dominated by a heavy tail
                "partners_per_user": {name: by_p[name][str(C.P_RND)] | {"by_p_rnd": by_p[name]} for name in C.CLASS_NAMES},
                "pairs_withheld_from_joint_table": withheld_joint,
                "edges_by_class": by_class,
                "users_with_no_friend_and_no_bridge": no_tie_by_p[str(C.P_RND)],
                "users_with_no_friend_and_no_bridge_by_p_rnd": no_tie_by_p,
                "aggregate_graph": {r["series"]: {k: v for k, v in r.items() if k != "series"} for r in final},
                "null_replica_mean_degree": [r["mean_degree"] for r in null_graph_rows],
                "mean_daily_degree": {
                    s: float(np.mean([r["mean_degree"] for r in daily if r["series"] == s]))
                    for s in ("observed", "random_replica_0")
                },
                **(
                    {
                        "mean_daily_clustering": {
                            s: float(np.mean([r["mean_clustering"] for r in daily if r["series"] == s]))
                            for s in ("observed", "random_replica_0")
                        }
                    }
                    if CLUSTERING
                    else {}
                ),
            },
        )
        for p in C.P_SENSITIVITY:
            print("p_rnd", p, "threshold days", thresholds[p][2], "overlap", thresholds[p][1])


if __name__ == "__main__":
    main()
