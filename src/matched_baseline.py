"""Follow-up checks on a finished run: matched usual time, label changes, inferred home.

    FF_WORK=<work dir of the run> uv run python src/matched_baseline.py

Reads work/ and work/robustness/ (never writes them) and writes three aggregate
tables to results/.

matched_baseline.csv
    ``pooled_usual`` is all stay time of everyone with a partner of the class.
    ``matched_usual`` is, for each half hour with a partner, the same person's
    usual share, averaged over those half hours. For places it is the same person
    in the same half-hour slot and day type; for the two day measures it is the
    same person only (they are properties of a day). The usual time includes the
    half hours with a partner, which makes the gap smaller, not larger.
    "Crowds removed" restricts both to time that can create contacts.
crowd_label_changes.csv
    What happens to each contact's label when crowded cells create no contact.
motif_inferred_home.csv
    fastmob starts and ends every day's motif at home. Share of the days of each
    social pattern on which no stay at home was observed.
"""

from __future__ import annotations

import polars as pl

import common as C
from motifs import CHUNK_USERS, ROLES, TIES, annotate, stay_visits

RUNS = (("all contacts", "", C.RESULTS), ("crowds removed", "robustness", C.RESULTS / "robustness"))
# measure -> (column, slot used for matching beyond the person)
MEASURES = {
    "at_work": ("work", ["working_day", "t"]),
    "at_home": ("home", ["working_day", "t"]),
    "neither_home_nor_work": ("neither", ["working_day", "t"]),
    "non_working_day": ("non_working", []),
    "day_without_work_stay": ("no_work_stay", []),
}


def person_time(work) -> pl.DataFrame:
    columns = ["uid", "d", "t", "purpose", "work_observed"]
    path = work / "person_bins.parquet"
    capped = "eligible" in pl.read_parquet_schema(path)
    frame = pl.read_parquet(path, columns=columns + (["eligible"] if capped else []))
    if capped:
        frame = frame.filter("eligible").drop("eligible")
    days = pl.read_parquet(work / "days.parquet").with_columns(pl.col("d").cast(pl.UInt8))
    return frame.join(days, on="d", how="left").select(
        "uid", "d", "t", "working_day",
        home=pl.col("purpose") == 0,
        work=pl.col("purpose") == 1,
        neither=pl.col("purpose") == 2,
        non_working=~pl.col("working_day"),
        no_work_stay=~pl.col("work_observed"),
    )


def matched_rows(run: str, work) -> list[dict]:
    time = person_time(work)
    meetings = pl.read_parquet(work / "person_meetings.parquet")
    time = time.join(meetings, on=["uid", "d", "t"], how="left").with_columns(pl.col("mask").fill_null(0))
    counts = pl.read_parquet(work / "user_class_counts.parquet")
    rows = []
    for k, name in enumerate(C.CLASS_NAMES):
        # everyone with a partner of the class
        own = time.join(counts.filter(pl.col(name) > 0).select("uid"), on="uid", how="semi")
        with_partner = own.filter(pl.col("mask") & (1 << k) > 0)
        users = with_partner["uid"].n_unique()
        if users < C.MIN_CELL_USERS:
            continue
        for measure, (column, slot) in MEASURES.items():
            keys = ["uid", *slot]
            usual = own.group_by(keys).agg(usual=pl.col(column).mean())
            matched = with_partner.join(usual, on=keys, how="left")["usual"]
            assert matched.null_count() == 0
            rows.append(
                {"run": run, "class": name, "measure": measure, "with_partner": with_partner[column].mean(),
                 "pooled_usual": own[column].mean(), "matched_usual": matched.mean(),
                 "matched_on": "+".join(["person", *("day type" if s == "working_day" else "half-hour slot" for s in slot)]),
                 "users": users}
            )
    return rows


def label_changes() -> pl.DataFrame:
    head = pl.read_parquet(C.WORK / "edges.parquet", columns=["a", "b", "class"])
    capped = pl.read_parquet(C.WORK / "robustness" / "edges.parquet", columns=["a", "b", "class"]).rename({"class": "after"})
    joined = head.join(capped, on=["a", "b"], how="full", coalesce=True)
    name = lambda c: pl.col(c).replace_strict(dict(enumerate(C.CLASS_NAMES)), default=None, return_dtype=pl.String).fill_null("no contact")
    return (
        joined.group_by("class", "after").agg(pairs=pl.len())
        .select(all_contacts=name("class"), crowds_removed=name("after"), pairs="pairs")
        .filter(pl.col("pairs") >= C.MIN_PAIRS)
        .sort("all_contacts", "crowds_removed")
    )


def inferred_home() -> pl.DataFrame:
    places = pl.read_parquet(C.WORK / "places.parquet")
    home = places.filter(pl.col("purpose") == "home").select("uid", home="location_id")
    table = pl.read_parquet(C.WORK / "stay_table.parquet")
    home_days = (
        stay_visits(table).join(home, on="uid").filter(pl.col("location_id") == pl.col("home"))
        .select("uid", "d").unique().with_columns(home_stay=pl.lit(True))
    )
    wanted = pl.read_csv(C.RESULTS / "motif_examples.csv").select("motif_id", "node_roles", "node_ties")
    out = []
    for run, folder, results in RUNS:
        work = C.WORK / folder if folder else C.WORK
        person = pl.read_parquet(C.WORK / folder / "person_bins.parquet", columns=["uid", "d", "t", "location_id", "routine"])
        meetings = pl.read_parquet(work / "person_meetings.parquet")
        cache: dict = {}
        parts = []
        for low in range(0, table["uid"].max() + 1, CHUNK_USERS):
            chunk = pl.col("uid").is_between(low, low + CHUNK_USERS - 1)
            days, _ = annotate(stay_visits(table.filter(chunk)), person.filter(chunk), meetings.filter(chunk), home, places, cache)
            parts.append(days.filter(pl.col("labels").is_not_null()).select("uid", "d", "motif_id", "labels"))
        days = pl.concat(parts)
        labels = days.select("labels").unique()
        codes = [[int(a) for a in text.split(".")] for text in labels["labels"]]
        labels = labels.with_columns(
            node_roles=pl.Series(["|".join(ROLES[a // 4] for a in c) for c in codes]),
            node_ties=pl.Series(["|".join(TIES[a % 4] for a in c) for c in codes]),
        )
        published = pl.read_csv(results / "motif_social_patterns.csv").select("motif_id", "node_roles", "node_ties", "user_days")
        found = (
            days.join(labels, on="labels")
            .join(wanted, on=["motif_id", "node_roles", "node_ties"], how="semi")
            .join(home_days, on=["uid", "d"], how="left")
            .group_by("motif_id", "node_roles", "node_ties")
            .agg(
                user_days=pl.len(),
                user_days_without_home_stay=pl.col("home_stay").is_null().sum(),
                users=pl.col("uid").filter(pl.col("home_stay").is_null()).n_unique(),
            )
        )
        check = found.join(published, on=["motif_id", "node_roles", "node_ties"], how="left", suffix="_published")
        assert check.filter(pl.col("user_days") != pl.col("user_days_published")).height == 0, "pattern counts differ"
        assert found.height == wanted.height
        # patterns where every day has a home stay have no users to count: keep them with a blank
        out.append(
            found.sort("user_days", descending=True).with_columns(
                run=pl.lit(run),
                share_without_home_stay=pl.col("user_days_without_home_stay") / pl.col("user_days"),
                users=pl.when(pl.col("users") > 0).then(pl.col("users")),
            ).select("run", "node_roles", "node_ties", "user_days", "user_days_without_home_stay",
                     "share_without_home_stay", "users")
        )
    out = pl.concat(out)
    assert out.filter(pl.col("users") < C.MIN_CELL_USERS).height == 0
    return out


def main() -> None:
    with C.Stage("matched usual time"):
        rows = []
        for run, folder, results in RUNS:
            part = matched_rows(run, C.WORK / folder if folder else C.WORK)
            # the work directory must be the one that produced results/
            published = pl.read_csv(results / "meetings_by_routine.csv").filter(pl.col("class") == "Friends")
            share = published.filter(pl.col("routine") == "at_work")["person_half_hours"].sum() / published["person_half_hours"].sum()
            mine = next(r for r in part if r["class"] == "Friends" and r["measure"] == "at_work")["with_partner"]
            assert abs(share - mine) < 1e-3, (run, share, mine, "FF_WORK does not match results/")
            rows += part
        C.write_csv(pl.DataFrame(rows), "matched_baseline.csv")
    with C.Stage("label changes"):
        C.write_csv(label_changes(), "crowd_label_changes.csv")
    with C.Stage("inferred home"):
        C.write_csv(inferred_home(), "motif_inferred_home.csv")


if __name__ == "__main__":
    main()
