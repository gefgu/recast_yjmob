"""Side by side: presence from every ping (earlier definition) vs stays.

results/comparison_any_ping/ holds the frozen outputs of the earlier run, in which
every observed ping counted as presence. This writes results/any_ping_vs_stays.csv
with the headline metrics of both, and of both crowded-cell robustness runs.
"""

from __future__ import annotations

import json

import polars as pl

import common as C
from robustness import comparison

# keys that were renamed between the two sets of outputs
EARLIER_NAMES = {"share_no_stay_observed": "share_no_stop_observed", "share_never_a_home_stay": "share_no_home_stop_in_period"}
EXTRA = [
    "dataset/share_of_pings_in_stays",
    "dataset/share_of_observed_user_days_with_a_stay",
    "dataset/filled_share_of_stay_time",
    "dataset/stay_person_half_hours",
]


def load(folder) -> dict:
    path = folder / "numbers.json"
    if not path.exists():
        return {}
    text = path.read_text()
    for new, old in EARLIER_NAMES.items():
        text = text.replace(f'"{old}"', f'"{new}"')
    return json.loads(text)


def main() -> None:
    earlier = C.RESULTS / "comparison_any_ping"
    columns = {
        "any_ping": load(earlier),
        "stays": load(C.RESULTS),
        "any_ping_robustness": load(earlier / "robustness"),
        "stays_robustness": load(C.RESULTS / "robustness"),
    }
    table = None
    for name, numbers in columns.items():
        # `comparison` lists the headline metrics; reuse it for one column at a time
        part = comparison(numbers, {}, extra=EXTRA).select("metric", pl.col("headline").alias(name))
        table = part if table is None else table.join(part, on="metric", maintain_order="left")
    table.write_csv(C.RESULTS / "any_ping_vs_stays.csv", float_precision=6)


if __name__ == "__main__":
    main()
