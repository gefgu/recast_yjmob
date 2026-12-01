"""Fail if anything in results/ breaks the publication rules.

- no user ids, calendar dates or timestamps in any table; coordinates only as
  cell centres in dataset_cells.csv
- no per-user maxima
- every table with a `users` column has at least 10 in every row
- tables that count pairs have at least 37 per row (so at least 10 users)
- no user count between 1 and 9 in numbers.json
- no partner band (share x users) describing 1 to 9 users, and no user count
  within 9 of the total, in numbers.json, recast_sensitivity.csv and the
  side-by-side tables
- no calendar date in results/ or the shareable docs
"""

from __future__ import annotations

import json
import re
import sys

import polars as pl

import common as C
from native_parity import check_reference_tables, validate_report

FORBIDDEN_COLUMNS = {"uid", "lat", "lon", "lng", "latitude", "longitude", "date", "timestamp", "max", "location_id"}
ALLOWED_COLUMNS = {"dataset_cells.csv": {"lat", "lon"}}  # cell centres, rows with >= 10 users
# column that must be >= MIN_PAIRS, per table counting pairs only
PAIR_TABLES = {
    "ccdf_persistence.csv": "observed_edges",
    "meeting_days_distribution.csv": "pairs",
    "meeting_hours_distribution.csv": "pairs",
    "pair_dominant_context.csv": "pairs",
    "persistence_overlap_joint.csv": "edges",
    "crowd_label_changes.csv": "pairs",
}
SHAREABLE_DOCS = ("docs/fastmob_friction.md", "docs/social_motifs_in_fastmob.md", "docs/friction_repros.py")
DATES = re.compile(r"\b20(19|20)-\d\d|\b(september|october|november) 20\d\d", re.IGNORECASE)


def check_numbers(node, path, problems):
    if isinstance(node, dict):
        for key, value in node.items():
            if key == "max":
                problems.append(f"{path}/{key}: a maximum")
            if key.startswith("users") and isinstance(value, (int, float)) and 0 < value < C.MIN_CELL_USERS:
                problems.append(f"{path}/{key}: {value} users")
            check_numbers(value, f"{path}/{key}", problems)


def small(count: float) -> bool:
    return 0.5 < count < C.MIN_CELL_USERS - 0.5


def check_shares(node, path, total, problems):
    """Band shares and near-total counts that point at fewer than MIN_CELL_USERS users."""
    if not isinstance(node, dict):
        return
    for key, value in node.items():
        if key == "distribution_share_of_users":
            problems += [f"{path}/{key}/{band}: {round(v * total)} users" for band, v in value.items() if small(v * total)]
        if key == "share_with_zero" and value is not None and (small(value * total) or small((1 - value) * total)):
            problems.append(f"{path}/{key}: a handful of users")
        if key.startswith("users") and isinstance(value, int) and small(total - value):
            problems.append(f"{path}/{key}: all but {total - value} users")
        check_shares(value, f"{path}/{key}", total, problems)


def check_partner_tables(folder, total, problems):
    path = folder / "recast_sensitivity.csv"
    if path.exists():
        for row in pl.read_csv(path, infer_schema_length=0).iter_rows(named=True):
            values = [v for k, v in row.items() if k.startswith("share_users_") and v]
            values += (row.get("merged_shares") or "").split(";")
            problems += [f"{path}: {row['class']} p_rnd {row['p_rnd']}: a band of {round(float(v) * total)} users"
                         for v in values if v and small(float(v) * total)]
    for path in (*folder.glob("headline_vs_robustness.csv"), *folder.glob("any_ping_vs_stays.csv")):
        for row in pl.read_csv(path, infer_schema_length=0).iter_rows(named=True):
            metric = row.pop("metric")
            for column, value in row.items():
                if not value:
                    continue
                share = "distribution_share_of_users" in metric or metric.endswith("share_with_zero")
                if share and small(float(value) * total):
                    problems.append(f"{path.name}: {metric} ({column}): a handful of users")
                if "users_with" in metric and not share and "share" not in metric and small(total - float(value)):
                    problems.append(f"{path.name}: {metric} ({column}): all but a handful of users")


def main() -> None:
    problems = [
        f"{path.relative_to(C.RESULTS)}: results may contain only aggregate CSV, JSON, and Markdown"
        for path in C.RESULTS.rglob("*")
        if path.is_file() and path.suffix not in {".csv", ".json", ".md"}
    ]
    candidates = ("robustness", "comparison_any_ping", "comparison_any_ping/robustness")
    folders = [C.RESULTS] + [C.RESULTS / name for name in candidates if (C.RESULTS / name).is_dir()]
    for folder in folders:
        for path in sorted(folder.glob("*.csv")):
            table = pl.read_csv(path, infer_schema_length=None)
            name = path.name
            problems += [f"{name}: column {c}" for c in table.columns
                         if c.lower() in FORBIDDEN_COLUMNS - ALLOWED_COLUMNS.get(name, set())]
            if "users" in table.columns and table.height and table["users"].min() < C.MIN_CELL_USERS:
                problems.append(f"{name}: a row with fewer than {C.MIN_CELL_USERS} users")
            if name in PAIR_TABLES and table.height and table[PAIR_TABLES[name]].min() < C.MIN_PAIRS:
                problems.append(f"{name}: a row with fewer than {C.MIN_PAIRS} pairs")
        if (folder / "numbers.json").exists():
            data = json.loads((folder / "numbers.json").read_text())
            check_numbers(data, folder.name, problems)
            total = data["recast"]["users"]
            check_shares(data, folder.name, total, problems)
            check_partner_tables(folder, total, problems)
    native_report = C.RESULTS / "native_parity.json"
    if native_report.exists():
        try:
            parity = json.loads(native_report.read_text())
            validate_report(parity)
            check_reference_tables(parity, C.RESULTS)
        except (ValueError, TypeError, KeyError, OSError) as exc:
            problems.append(f"{native_report.name}: {exc}")
    shareable = [*C.RESULTS.rglob("*.md"), *C.RESULTS.rglob("*.json"), *C.RESULTS.rglob("*.csv")]
    shareable += [C.ROOT / name for name in SHAREABLE_DOCS]
    shareable += sorted((C.ROOT / "snippets").glob("*.py"))
    for path in shareable:
        found = DATES.search(path.read_text())
        if found:
            problems.append(f"{path.name}: contains '{found.group(0)}'")
    if problems:
        sys.exit("publication check FAILED:\n  " + "\n  ".join(problems))
    print(f"publication check passed ({len(shareable)} files)")


if __name__ == "__main__":
    main()
