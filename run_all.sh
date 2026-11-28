#!/usr/bin/env bash
# Rebuild every file in results/ from the raw parquet.
#   YJMOB_PATH=/path/to/yjmob_wgs84_simple.parquet ./run_all.sh
# Needs about 80 GB of free RAM for the 100k-user network. Logs go to logs/.
set -euo pipefail
cd "$(dirname "$0")"
: "${YJMOB_PATH:?set YJMOB_PATH to yjmob_wgs84_simple.parquet}"
export YJMOB_PATH
if [ -n "${FF_MAX_USERS:-}" ]; then echo "WARNING: pilot on uid < $FF_MAX_USERS; the network differs, do not publish"; fi
mkdir -p logs "${FF_WORK:-work}" "${FF_RESULTS:-results}"
rm -f "${FF_RESULTS:-results}"/*.csv "${FF_RESULTS:-results}"/numbers.json
uv sync --frozen
for stage in prepare recast places routine motifs; do
    echo "=== $stage"
    /usr/bin/time -f "$stage: wall %es, peak rss %MkB" uv run --frozen python "src/$stage.py" 2>&1 | tee "logs/$stage.log"
done
for snippet in snippets/*.py; do
    echo "=== $snippet"
    uv run --frozen python "$snippet" > "logs/$(basename "$snippet" .py).log"
done
echo "done"
