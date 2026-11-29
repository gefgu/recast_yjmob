"""Shared paths, constants and small helpers.

Environment variables
  YJMOB_PATH   (required for prepare.py) path to yjmob_wgs84_simple.parquet
  FF_WORK      directory for per-user intermediates (default ./work, git-ignored)
  FF_RESULTS   directory for publishable aggregates (default ./results)
  FF_CROWD_QUANTILE  robustness.py only (default 0.95)
  FF_MAX_CELL_CROWD  robustness run (set by robustness.py): a cell and half hour
               with more observed users than this creates no contact
  FF_MAX_USERS pilot only: keep uid < N. Changes the network; never use for results.
"""

from __future__ import annotations

import json
import os
import resource
import time
from pathlib import Path

import polars as pl

ROOT = Path(__file__).resolve().parents[1]
WORK = Path(os.environ.get("FF_WORK", ROOT / "work"))
RESULTS = Path(os.environ.get("FF_RESULTS", ROOT / "results"))
MAX_USERS = int(os.environ.get("FF_MAX_USERS", "0")) or None

CROWD_CAP = int(os.environ.get("FF_MAX_CELL_CROWD", "0")) or None

BIN_MIN = 30
BINS_PER_DAY = 48
# Placeholder origin for the datetimes handed to fastmob: d=0 is mapped to an
# arbitrary Sunday so that d % 7 keeps the weekday cycle seen in the data. It is
# not the dataset's calendar, which is hidden.
EPOCH = "2000-01-02"
# The dataset descriptor advises excluding day 27.
EXCLUDED_DAYS = (27,)

P_RND = 1e-3
P_SENSITIVITY = (1e-2, 1e-3, 1e-4)
REPLICAS = 5
SEED = 42
MIN_ENCOUNTER_MIN = 30  # any value in 1..30 is equivalent with 30-min bins

# Publication rule: no published row or count describing fewer than this many users.
MIN_CELL_USERS = 10
# A row that counts pairs: 37 pairs cannot come from 9 users (9 users make 36),
# so it always involves at least MIN_CELL_USERS of them.
MIN_PAIRS = 37

CLASS_NAMES = ["Friends", "Bridges", "Acquaintances", "Random"]
PURPOSES = ["home", "work", "other"]  # codes 0, 1, 2

# A day index counts as a "working day" when the share of its pings that fall in
# 07:00-09:00 exceeds this. Derived from the data itself, no calendar needed.
WORKDAY_AM_SHARE = 0.11


def ensure_dirs() -> None:
    WORK.mkdir(parents=True, exist_ok=True)
    RESULTS.mkdir(parents=True, exist_ok=True)


def write_csv(df: pl.DataFrame, name: str) -> None:
    df.write_csv(RESULTS / name, float_precision=8)


def censor(count: int):
    """A user count as published: exact if 0 or >= MIN_CELL_USERS, else "<10"."""
    return int(count) if count == 0 or count >= MIN_CELL_USERS else f"<{MIN_CELL_USERS}"


def censor_users(count: int, total: int):
    """Like ``censor``, also hiding a count whose complement is 1-9 users."""
    if 0 < total - count < MIN_CELL_USERS:
        return f">{total - MIN_CELL_USERS}"
    return censor(count)


def merge_band_shares(shares: dict[str, float], total: int) -> dict[str, float]:
    """Merge adjacent partner bands until none describes 1-9 users.

    ``shares`` maps band labels ("0", "1-4", ..., "500+"), in order, to shares of
    ``total`` users. A merged band is relabelled from its ends ("0-4", "100+").
    """
    groups = [[label, label, share] for label, share in shares.items()]
    small = lambda share: 0 < round(share * total) < MIN_CELL_USERS
    while len(groups) > 1 and any(small(g[2]) for g in groups):
        i = next(i for i, g in enumerate(groups) if small(g[2]))
        neighbours = [j for j in (i - 1, i + 1) if 0 <= j < len(groups)]
        # prefer a neighbour with people in it (an empty one would hide nothing)
        j = min(neighbours, key=lambda j: (groups[j][2] == 0, groups[j][2]))
        a, b = sorted((i, j))
        groups[a : b + 1] = [[groups[a][0], groups[b][1], groups[a][2] + groups[b][2]]]

    def label(first: str, last: str) -> str:
        if first == last:
            return first
        low = first.split("-")[0].rstrip("+")
        return f"{low}+" if last.endswith("+") else f"{low}-{last.split('-')[-1]}"

    return {label(a, b): round(share, 12) for a, b, share in groups}


def merge_bins(guard, minimum: int) -> list[tuple[int, int]]:
    """Group consecutive rows (inclusive index ranges) until ``guard`` sums to ``minimum``."""
    bins, start, total = [], 0, 0
    for i, value in enumerate(guard):
        total += int(value)
        if total >= minimum:
            bins.append((start, i))
            start, total = i + 1, 0
    if start < len(guard):
        if bins:
            bins[-1] = (bins[-1][0], len(guard) - 1)
        else:
            bins.append((start, len(guard) - 1))
    return bins


def update_numbers(section: str, values: dict) -> None:
    """Merge one section into results/numbers.json (deterministic content only)."""
    path = RESULTS / "numbers.json"
    data = json.loads(path.read_text()) if path.exists() else {}
    data[section] = values
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")


class Stage:
    """Print wall time and peak RSS (not written to results: not reproducible)."""

    def __init__(self, name: str):
        self.name = name

    def __enter__(self):
        self.t = time.perf_counter()
        return self

    def __exit__(self, *exc):
        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024**2
        print(f"[{self.name}] {time.perf_counter() - self.t:.1f}s  peak_rss={peak:.1f}GiB", flush=True)
