# These results are NOT yet on the stay definition

The code, `README.md` and the docs describe the stay definition
(`src/staydef.py`), but the pipeline has not been rerun with it. Every CSV and
`numbers.json` here and in `robustness/` still comes from the earlier any-ping
run, identical to `comparison_any_ping/`. `any_ping_vs_stays.csv` does not exist
yet. Column and key names in the README may differ for motifs
(`share_no_stop_observed` there is `share_no_stay_observed` in the new code).

`run_all.sh` removes this file when a full run succeeds.
