"""The one stay definition used by RECAST, meeting statistics, routine, baselines and motifs.

A stay is, for one user and within one day, a run of successive observed pings in
the same cell, with no other cell observed in between and at most
MAX_MISSING_BINS missing half hours between neighbouring pings. It needs at least
MIN_PINGS pings. It covers its first to its last bin inclusive, so the missing
bins in between count as presence ("filled", inferred time). A cell seen in a
single ping is not a stay. Nothing is ever extended past the last ping.
"""

from __future__ import annotations

import polars as pl

import common as C

MAX_MISSING_BINS = 2  # at most one hour without a ping inside a stay
MIN_PINGS = 2


def stay_table(pings: pl.DataFrame) -> pl.DataFrame:
    """One row per stay from ``pings`` (uid, location_id, bin), sorted by (uid, bin)."""
    day = pl.col("bin") // C.BINS_PER_DAY
    new = (
        (pl.col("uid") != pl.col("uid").shift())
        | (day != day.shift())
        | (pl.col("location_id") != pl.col("location_id").shift())
        | (pl.col("bin").cast(pl.Int64) - pl.col("bin").shift().cast(pl.Int64) > MAX_MISSING_BINS + 1)
    ).fill_null(True)
    return (
        pings.with_columns(run=new.cum_sum())
        .group_by("run", maintain_order=True)
        .agg(
            pl.col("uid").first(),
            pl.col("location_id").first(),
            pl.col("bin").first().alias("first_bin"),
            pl.col("bin").last().alias("last_bin"),
            n_pings=pl.len(),
        )
        .filter(pl.col("n_pings") >= MIN_PINGS)
        .drop("run")
    )


def stay_bins(table: pl.DataFrame, pings: pl.DataFrame) -> pl.DataFrame:
    """Every half hour covered by a stay; ``observed`` is false for the filled ones."""
    covered = (
        table.select("uid", "location_id", bin=pl.int_ranges("first_bin", pl.col("last_bin") + 1))
        .explode("bin")
        .with_columns(pl.col("bin").cast(pings.schema["bin"]))
    )
    return (
        covered.join(pings.select("uid", "bin", observed=pl.lit(True)), on=["uid", "bin"], how="left")
        .with_columns(pl.col("observed").fill_null(False))
        .sort("uid", "bin")
    )
