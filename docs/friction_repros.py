"""Reproductions for docs/fastmob_friction.md. Synthetic data only.

Run: uv run python docs/friction_repros.py
"""
from datetime import datetime, timedelta

import polars as pl
from fastmob import Locations, Staypoints
from fastmob.social import recast_from_staypoints, temporal_graph_from_staypoints

T0 = datetime(2024, 1, 1)  # a Monday


def sp(rows, **extra):
    df = pl.DataFrame(rows, schema=["uid", "location_id", "started_at", "finished_at"], orient="row")
    return Staypoints(df.with_columns(**extra) if extra else df, uid_col="uid")


def user_catalogue(pairs, purpose=None):
    data = {"uid": [u for u, _ in pairs], "location_id": [c for _, c in pairs],
            "center_lat": [10.0] * len(pairs), "center_lng": [20.0] * len(pairs)}
    if purpose:
        data["purpose"] = purpose
    return Locations(pl.DataFrame(data), uid_col="uid", scope="user", scheme="external")


def h(hours):
    return T0 + timedelta(hours=hours)


print("--- user vs global catalogue")
stays = sp([(0, 7, h(9), h(10))])
try:
    recast_from_staypoints(stays, user_catalogue([(0, 7)]))
except ValueError as e:
    print("recast with user-scoped Locations:", e)
glob = Locations(pl.DataFrame({"location_id": [7], "center_lat": [10.0], "center_lng": [20.0]}), scope="global")
try:
    glob.identify(stays)
except ValueError as e:
    print("identify with global Locations:", e)

print("--- identify: one weekday visit is enough to be 'work'")
rows = [(0, 1, h(24 * d + 22), h(24 * d + 30)) for d in range(10)] + [(0, 2, h(12), h(12.5))]
print(user_catalogue([(0, 1), (0, 2)]).identify(sp(rows)).df.select("location_id", "purpose"))

print("--- RECAST days are UTC days, also for timezone-aware timestamps")
pair = pl.DataFrame({"uid": [0, 1], "location_id": [7, 7],
                     "started_at": [h(4)] * 2, "finished_at": [h(6)] * 2})
for label, table in [
    ("naive local 04:00-06:00", pair),
    ("same clock, tz=Etc/GMT-5 (UTC+5)", pair.with_columns(pl.col("started_at", "finished_at").dt.replace_time_zone("Etc/GMT-5"))),
]:
    graph = temporal_graph_from_staypoints(Staypoints(table, uid_col="uid"), glob)
    print(label, "-> time steps:", graph.time_steps, "daily edges:", len(graph.edge_from))

print("--- min_minutes_for_encounter with 30-min bins")
pair = sp([(0, 7, h(9), h(9.5)), (1, 7, h(9), h(9.5))])
for minutes in (1, 5, 30, 31):
    print(minutes, "min -> edges:", len(temporal_graph_from_staypoints(pair, glob, min_minutes_for_encounter=minutes).edge_from))

print("--- daily motifs: a user is dropped if the input visits never include home")
cat = user_catalogue([(0, 1), (0, 2), (0, 3)], purpose=["home", "other", "other"])
away = sp([(0, 2, h(9), h(11)), (0, 3, h(12), h(14))])
print("rows returned:", len(away.generate_daily_motifs(cat)))

print("--- daily motifs: an overnight stay only counts on its start date")
rows = [(0, 1, h(0), h(8)), (0, 2, h(20), h(34)), (0, 3, h(36), h(38)), (0, 1, h(40), h(44))]
print(sp(rows).generate_daily_motifs(cat))
print("places on day 2:", (sp(rows).generate_daily_motifs(cat)["motif_id"] // 2**36).to_list()[1], "(cell 2 until 10:00 is missing)")

print("--- generate_daily_motifs docstring says global Locations; it requires user-scoped")
try:
    away.generate_daily_motifs(glob)
except ValueError as e:
    print(e)

print("--- daily motifs: no node -> location mapping in the output")
print(sp([(0, 1, h(0), h(8)), (0, 2, h(9), h(11))]).generate_daily_motifs(cat).columns)
