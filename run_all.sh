#!/usr/bin/env bash
# Rebuild every file in results/ from the raw parquet.
#   YJMOB_PATH=/path/to/yjmob_wgs84_simple.parquet ./run_all.sh
# FF_ROBUSTNESS=1 also runs the crowded-cell check (results/robustness/).
# With a finished work/ directory it can be run alone: uv run python src/robustness.py
# Needs about 80 GB of free RAM for the 100k-user network. Logs go to logs/.
set -euo pipefail
cd "$(dirname "$0")"
: "${YJMOB_PATH:?set YJMOB_PATH to yjmob_wgs84_simple.parquet}"
export YJMOB_PATH
if [ -n "${FF_MAX_USERS:-}" ]; then echo "WARNING: pilot on uid < $FF_MAX_USERS; the network differs, do not publish"; fi
mkdir -p logs "${FF_WORK:-work}" "${FF_RESULTS:-results}"
# dataset_cells.csv is read by the figures; prepare overwrites it in place
find "${FF_RESULTS:-results}" -maxdepth 1 \( -name '*.csv' ! -name dataset_cells.csv -o -name numbers.json \) -delete
rm -f "${FF_RESULTS:-results}"/robustness/*.csv "${FF_RESULTS:-results}"/robustness/numbers.json
uv sync --frozen
for stage in prepare recast places routine motifs; do
    echo "=== $stage"
    /usr/bin/time -f "$stage: wall %es, peak rss %MkB" uv run --frozen python "src/$stage.py" 2>&1 | tee "logs/$stage.log"
done
if [ "${FF_ROBUSTNESS:-0}" = "1" ]; then
    echo "=== robustness"
    /usr/bin/time -f "robustness: wall %es, peak rss %MkB" uv run --frozen python src/robustness.py 2>&1 | tee logs/robustness.log
    # needs both runs; the figures read its tables
    uv run --frozen python src/matched_baseline.py 2>&1 | tee logs/matched_baseline.log
fi
if [ -f "${FF_RESULTS:-results}/comparison_any_ping/numbers.json" ]; then
    uv run --frozen python src/compare_definitions.py
fi
uv run --frozen python src/check_publishable.py
for snippet in snippets/*.py; do
    echo "=== $snippet"
    uv run --frozen python "$snippet" > "logs/$(basename "$snippet" .py).log"
done
rm -f "${FF_RESULTS:-results}/PENDING_RERUN.md"
echo "done"
