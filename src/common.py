"""Shared paths, constants and small helpers.

Environment variables
  YJMOB_PATH   (required for prepare.py) path to yjmob_wgs84_simple.parquet
  FF_WORK      directory for per-user intermediates (default ./work, git-ignored)
  FF_RESULTS   directory for publishable aggregates (default ./results)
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

BIN_MIN = 30
BINS_PER_DAY = 48
EPOCH = "2019-09-15"  # the timestamp of d=0 in the input file

P_RND = 1e-3
P_SENSITIVITY = (1e-2, 1e-3, 1e-4)
REPLICAS = 5
SEED = 42
MIN_ENCOUNTER_MIN = 30  # any value in 1..30 is equivalent with 30-min bins

# Publication rule: no aggregate row describing fewer than this many users.
MIN_CELL_USERS = 10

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
