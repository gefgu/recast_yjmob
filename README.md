# RECAST on YJMob100K

This repository shows how to use [Fastkit-Mobility](https://github.com/gefgu/fastmob) and RECAST to describe repeated co-presence in a sparse mobility benchmark. It reconstructs stays, builds daily contact graphs, compares them with an expected-degree null, and summarizes inferred ties by time, place, and daily routine.

The all-contact analysis covers 100,000 users and 74 days. At `p_rnd=0.001`, the median is four inferred friends. RECAST classifies repeated co-presence as a **Friend** tie. The dataset contains no surveyed friendships. See [results and definitions](results/README.md) and [data provenance](docs/data_provenance.md).

## Reproduce

Install [uv](https://docs.astral.sh/uv/) and make a local copy of the prepared YJMob100K input described in the provenance notes. The unmodified release CSV needs conversion to the documented parquet schema. The raw tracks and user-level intermediates are outside the published results.

```sh
YJMOB_PATH=/absolute/path/to/yjmob_wgs84_simple.parquet FF_ROBUSTNESS=1 bash run_all.sh
```

The runner uses the locked Python 3.12 environment and needs about 80 GB of free RAM for the full network. It prints the locations of the work files, results, and logs. By default these are in a fresh Git-ignored directory under `work/`. Set `FF_WORK`, `FF_RESULTS`, and `FF_LOGS` to choose other empty directories. The checked-in tables remain available for comparison.

- [Aggregate outputs and their units](results/README.md)
- [Reproduction notes, native build parity, and motif denominators](docs/reproduction.md)
- [Figure generators](src/figures.py) and [slide chart generator](src/slide_figures.py)
- [FastMob API examples](snippets/)

Generate figures from the checked-in aggregates with `uv run --no-project src/figures.py` or `uv run --no-project src/slide_figures.py /path/to/output`. The slide chart generator uses both the all-contact and robustness tables.

## Cite the data and method

- Yabe et al. (2024). YJMob100K. *Scientific Data*, 11, 397. [Data descriptor](https://doi.org/10.1038/s41597-024-03237-9) · [Dataset release, CC BY 4.0](https://zenodo.org/records/10142719)
- Vaz de Melo et al. (2015). RECAST. *Performance Evaluation*, 87, 19–36. [Paper](https://doi.org/10.1016/j.peva.2015.01.005)
- Pintér (2024). Revealing urban area from mobile positioning data. *Scientific Reports*, 14, 30948. [Paper](https://doi.org/10.1038/s41598-024-82006-5)
