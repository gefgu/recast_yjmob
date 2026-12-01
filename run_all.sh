#!/usr/bin/env bash
# Rebuild into fresh local output directories from the raw parquet.
#   YJMOB_PATH=/path/to/yjmob_wgs84_simple.parquet ./run_all.sh
# FF_ROBUSTNESS=1 also runs the crowded-cell check (results/robustness/).
# With a finished work/ directory it can be run alone: uv run python src/robustness.py
# Needs about 80 GB of free RAM for the 100k-user network.
set -euo pipefail
cd "$(dirname "$0")"
: "${YJMOB_PATH:?set YJMOB_PATH to yjmob_wgs84_simple.parquet}"
[[ -r "$YJMOB_PATH" ]] || { echo "Input parquet is unreadable: $YJMOB_PATH" >&2; exit 1; }
export YJMOB_PATH
if [ -n "${FF_MAX_USERS:-}" ]; then
    echo "WARNING: pilot on uid < $FF_MAX_USERS; do not use its output as published results" >&2
fi
for folder in "${FF_WORK:-}" "${FF_RESULTS:-}" "${FF_LOGS:-}"; do
    if [[ -n "$folder" && -e "$folder" ]]; then
        if [[ ! -d "$folder" || -n "$(find "$folder" -mindepth 1 -maxdepth 1 -print -quit)" ]]; then
            echo "Choose a fresh output directory: $folder" >&2
            exit 1
        fi
    fi
done
if [[ -n "${FF_RESULTS:-}" ]]; then
    result_path=$(realpath -m -- "$FF_RESULTS")
    for folder in "${FF_WORK:-}" "${FF_LOGS:-}"; do
        [[ -z "$folder" ]] && continue
        private_path=$(realpath -m -- "$folder")
        if [[ "$private_path/" = "$result_path/"* ]]; then
            echo "Work and logs must be outside the results directory: $folder" >&2
            exit 1
        fi
    done
fi
uv sync --frozen
mkdir -p work
run_dir=$(mktemp -d "$PWD/work/run.XXXXXX")
export FF_WORK="${FF_WORK:-$run_dir/work}"
export FF_RESULTS="${FF_RESULTS:-$run_dir/results}"
FF_LOGS="${FF_LOGS:-$run_dir/logs}"
mkdir -p "$FF_LOGS" "$FF_WORK" "$FF_RESULTS"
printf 'Work: %s\nResults: %s\nLogs: %s\n' "$FF_WORK" "$FF_RESULTS" "$FF_LOGS"
for stage in prepare recast places routine motifs; do
    echo "=== $stage"
    /usr/bin/time -f "$stage: wall %es, peak rss %MkB" uv run --frozen python "src/$stage.py" 2>&1 | tee "$FF_LOGS/$stage.log"
done
if [ "${FF_ROBUSTNESS:-0}" = "1" ]; then
    echo "=== robustness"
    /usr/bin/time -f "robustness: wall %es, peak rss %MkB" uv run --frozen python src/robustness.py 2>&1 | tee "$FF_LOGS/robustness.log"
    # needs both runs; the figures read its tables
    uv run --frozen python src/matched_baseline.py 2>&1 | tee "$FF_LOGS/matched_baseline.log"
fi
uv run --frozen python src/check_publishable.py
for snippet in snippets/*.py; do
    echo "=== $snippet"
    uv run --frozen python "$snippet" > "$FF_LOGS/$(basename "$snippet" .py).log"
done
echo "done"
