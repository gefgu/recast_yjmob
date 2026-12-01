# Reproduction and native-build parity

## What was reproduced

The repository’s original analysis is the reference. The analytical window omits day 27 and compacts the remaining days for RECAST. Stay episodes allow up to two missing half-hour bins and require two pings in one cell. Working days are inferred from morning ping share. Home and work are inferred from raw-ping frequency. The robustness run removes stay bins above the 95th percentile of occupancy, weighted by person-half-hours.

An independent reconstruction from the talk used a different excluded day, a calendar-based day type, stay-based home and work labels, and broader motif filters. Its counts are useful for explaining why independent implementations can differ. The exact values in this repository come from its own preparation and motif pipeline.

## Native builds on the same inputs

`results/native_parity.json` compares the FastMob 0.3.4 source, the Roaring revision with its feature disabled, and the same revision with `recast-roaring-persistence` enabled. All three receive the original pipeline’s prepared stays and cells. The comparison canonicalizes undirected endpoints, sorts by pair, and checks the exact output bytes via SHA-256, plus the thresholds, day count, and class totals. The native profile verifies whether Roaring ran, and the publication checker compares the reference counts and thresholds with the original sensitivity tables. The public result records aggregate counts and agreement. Pair IDs, arrays, and array digests are not published.

The six cases combine all contacts or crowd filtering with `p_rnd` of 0.01, 0.001, and 0.0001. Each uses five random replicas, seed 42, and a 30-minute minimum encounter. This is a parity check. It makes no timing or speedup claim.

After running the full pipeline with `FF_ROBUSTNESS=1`, use the work and results directories printed by the runner. On Linux with Rust, a C toolchain, Git, and uv available:

```sh
FF_WORK=/path/to/run/work FF_RESULTS=/path/to/run/results bash run_native_parity.sh
```

The script builds the pinned sources in an isolated local work directory. To reuse existing builds, pass their source directories and shared libraries to `src/native_parity.py`. Run the comparator sequentially by default. `--jobs` permits concurrent classifier processes when there is enough RAM.

## Reading the daily-routine slide

A person-day is one person on one observation day. An encounter is a stay overlap with a RECAST-inferred friend in the same cell and half-hour. Each card uses **all 4,702,913 person-days with a motif** as its denominator, including motif days without a friend.

| Motif statistic | Count | Share |
|---|---:|---:|
| Any friend encounter on a motif day | 2,000,059 | 42.5% |
| Home–work, friend annotation at work only and no social annotation at home | 357,717 | 7.6% |
| Home-only motif, friend at home | 332,832 | 7.1% |
| Home–other, friend annotation at home only and no social annotation at the other node | 119,379 | 2.5% |
| Home–other, friend annotation at the other node only and no social annotation at home | 109,070 | 2.3% |

The cards identify an exact directed motif with ordered node roles and strongest tie labels. Checking whether a day had two places and a friend at one of them also admits other patterns. The original `motif_examples.csv` reports the exact cards. Its inferred-home counts use the corresponding card as the denominator. Home was unobserved on 307,825 of the 357,717 home–work card days and on 90,242 of the 109,070 home–other card days with a friend at the other cell. The separate 29.4% headline counts 2,079,379 friend days among all 7,063,787 person-days with an observed ping.

For the time-of-day charts, each line uses a different pool of hours. A person-half-hour with at least one inferred friend counts once in friend time. Usual time includes all stay half-hours for the same group, including friend time. Each hourly distribution is normalized within its own day type.

The slide chart generator also writes `random-aggregate.png` and `shared-motif-node.png`. Both diagrams use synthetic example nodes.

## Publication checks

Run `uv run --frozen python src/check_publishable.py` to check the aggregates against the documented rules. The checks cover a defined set of columns, minimum counts, and the native comparison schema. Cross-table differencing and re-identification risk have not been audited. Keep raw data, user-level intermediates, and work logs outside published outputs.
