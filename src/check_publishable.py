"""Fail if anything in results/ breaks the publication rules.

- no user ids, calendar dates or timestamps in any table; coordinates only as
  cell centres in dataset_cells.csv
- no per-user maxima
- every table with a `users` column has at least 10 in every row
- tables that count pairs have at least 37 per row (so at least 10 users)
- no user count between 1 and 9 in numbers.json
- no calendar date in results/ or the shareable docs
"""

from __future__ import annotations

import json
import re
import sys

import polars as pl

import common as C

FORBIDDEN_COLUMNS = {"uid", "lat", "lon", "lng", "latitude", "longitude", "date", "timestamp", "max", "location_id"}
ALLOWED_COLUMNS = {"dataset_cells.csv": {"lat", "lon"}}  # cell centres, rows with >= 10 users
# column that must be >= MIN_PAIRS, per table counting pairs only
PAIR_TABLES = {
    "ccdf_persistence.csv": "observed_edges",
    "meeting_days_distribution.csv": "pairs",
    "meeting_hours_distribution.csv": "pairs",
    "pair_dominant_context.csv": "pairs",
    "persistence_overlap_joint.csv": "edges",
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


def main() -> None:
    problems = []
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
            check_numbers(json.loads((folder / "numbers.json").read_text()), folder.name, problems)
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
