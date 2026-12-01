#!/usr/bin/env bash
# Build the pinned native variants and compare the repository's prepared inputs.
set -euo pipefail
cd "$(dirname "$0")"
: "${FF_WORK:?set FF_WORK to the completed full-run work directory}"
: "${FF_RESULTS:?set FF_RESULTS to the completed full-run results directory}"
for file in "$FF_WORK/"{cells,stays}.parquet "$FF_WORK/robustness/"{cells,stays}.parquet; do
    [[ -s "$file" ]] || { echo "Missing prepared input: $file" >&2; exit 1; }
done
uv sync --frozen
python_bin="$PWD/.venv/bin/python"
mkdir -p work
build_dir=$(mktemp -d "$PWD/work/native-build.XXXXXX")
git clone https://github.com/gefgu/fastmob.git "$build_dir/fastmob"
release=4fdd79b86ace71852f18eca18301351169f01d58
roaring=1d72cb93ab01de2c60d2a08afe5097571b43fe60
git -C "$build_dir/fastmob" worktree add --detach "$build_dir/release" "$release"
git -C "$build_dir/fastmob" worktree add --detach "$build_dir/roaring" "$roaring"
export CARGO_TARGET_DIR="$build_dir/target"
export PYO3_PYTHON="$python_bin"
export CARGO_PROFILE_FAST_RELEASE_LTO=off
for variant in release feature-off roaring; do
    source_dir=roaring
    features=simd,pyo3/extension-module
    [[ "$variant" != release ]] || source_dir=release
    [[ "$variant" != roaring ]] || features+=,recast-roaring-persistence
    (
        cd "$build_dir/$source_dir"
        cargo build --locked --profile fast-release -p fastmob-py --no-default-features --features "$features"
    )
    cp "$CARGO_TARGET_DIR/fast-release/libfastmob.so" "$build_dir/$variant.so"
done
"$python_bin" src/native_parity.py \
    --release "$build_dir/release" "$build_dir/release.so" \
    --feature-off "$build_dir/roaring" "$build_dir/feature-off.so" \
    --roaring "$build_dir/roaring" "$build_dir/roaring.so" \
    --crowd-work "$FF_WORK/robustness" --output "$FF_RESULTS/native_parity.json"
"$python_bin" src/check_publishable.py
