"""Build the fastmob objects used by several stages."""

from __future__ import annotations

import polars as pl
from fastmob import Locations, Staypoints

import common as C


def cells() -> pl.DataFrame:
    return pl.read_parquet(C.WORK / "cells.parquet").rename({"lat": "center_lat", "lon": "center_lng"})


def global_locations() -> Locations:
    """One row per 500 m cell of the dataset (not H3)."""
    return Locations(cells(), scope="global", scheme="external")


def merged_staypoints() -> Staypoints:
    """Merged stays. No coordinates: places come from the Locations catalogue."""
    stays = pl.read_parquet(C.WORK / "stays.parquet", columns=["uid", "location_id", "started_at", "finished_at"])
    return Staypoints(stays, uid_col="uid")


def bin_staypoints() -> Staypoints:
    """One 30-min staypoint per ping (input of the home/work rule, see places.py)."""
    pings = pl.read_parquet(C.WORK / "pings.parquet")
    origin = pl.lit(C.EPOCH).str.to_datetime(time_unit="us")
    start = origin + pl.duration(minutes=pl.col("bin").cast(pl.Int64) * C.BIN_MIN, time_unit="us")
    return Staypoints(
        pings.select(
            "uid",
            "location_id",
            started_at=start,
            finished_at=start + pl.duration(minutes=C.BIN_MIN, time_unit="us"),
        ),
        uid_col="uid",
    )


def user_locations() -> Locations:
    """One row per (uid, cell) the user was seen in; location_id is the global cell id."""
    pairs = pl.read_parquet(C.WORK / "stays.parquet", columns=["uid", "location_id"]).unique().sort("uid", "location_id")
    table = pairs.join(cells(), on="location_id", how="left", maintain_order="left")
    return Locations(table, uid_col="uid", scope="user", scheme="external")
