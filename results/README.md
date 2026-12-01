# results/

Aggregates only. No file has a user identifier or a calendar date, and no row is
a trace. The only coordinates are cell centres in `dataset_cells.csv`. Rebuild with `YJMOB_PATH=... FF_ROBUSTNESS=1 ./run_all.sh`
from the repository root. This writes to a fresh local directory and runs `src/check_publishable.py` at the end.

## Read this first

- **Stay** (the one presence definition, `src/staydef.py`): for one user, within
  one day, successive observed pings in the same cell, no other cell observed in
  between, at most 2 missing half hours (1 hour) between neighbouring pings, at
  least 2 pings. It covers first to last bin inclusive, so the missing bins
  between count as presence (**filled**, inferred; see
  `dataset.filled_share_of_stay_time`). A single-ping visit is not a stay. The
  same stays drive RECAST, meeting statistics, routine, baselines and motifs.
- Home/work labels and the dataset tables (map, days, slots) use **all observed
  pings**, not only stay time.
- A **meeting** is two users both in a stay in the same 500 m cell with at least
  one shared half hour. It is a proxy for co-presence, partly inferred where a
  half hour is filled. Nobody observed two people meeting.
- A **contact** (edge, pair) is two users with at least one meeting in the
  period. 74 days are analysed: day 27 is excluded, as the dataset descriptor
  advises.
- **Friends / Bridges / Acquaintances / Random** are RECAST's labels
  (persistence and topological overlap above or below thresholds from a random
  null). They are not surveyed friendships.
- **home / work / other** are heuristic labels of a user's cells. **work is the
  most frequent weekday daytime (08:00-18:00) cell other than home. It is not a
  verified workplace**: students, retired people and shoppers get one too.
- **Lead with distributions, not means.** Partner counts have a very heavy tail:
  many users have none and a few have hundreds or thousands.
- **Every partner count depends on `p_rnd`** (main value 0.001). Quote it with
  the 0.01 and 0.0001 values: `numbers.json` `recast.partners_per_user.<class>.by_p_rnd`,
  also under `meetings.by_class.<class>.partner_counts_by_p_rnd`, and
  `recast_sensitivity.csv`. All context, routine and motif results use 0.001 only.

## Units

- **person half hours** (primary): one per user and half hour with at least one
  partner of the class, however many partners are there. In context tables a
  person half hour with several partners is split between their contexts, so it
  still counts once (hence fractions).
- **pair half hours**: one per pair per shared half hour; **sides** count both
  members. This grows with the square of the crowd, so busy cells dominate it.
  It is kept for comparison and always named.
- **meeting days** = distinct days with a meeting (= persistence x 74).
  **meeting hours** = shared half hours x 0.5. Both are per pair.
- **Baselines** are all stay half hours (time that can create contacts) of the
  users who have at least one partner of that class. Compare with the baseline
  before saying that meetings concentrate somewhere.
- **t** is the half-hour slot 0-47; **d** the day index 0-74 (27 absent);
  **x, y** the dataset's grid indices 1-200 (x grows northwards, y eastwards). **working_day** is derived from the
  data (share of the day's pings in slots 14-17 above 0.11), not from a calendar.

## Limitations to carry into any text

- The random null (T-RND) preserves each user's daily degree in expectation. It
  has **no geography**: any two users are as likely to be paired as two who live
  and move in the same area. Spatial structure alone can therefore look
  significant.
- Contacts and the `Friends` class concentrate in very crowded cells; see
  `meetings.by_class.<class>.crowding` and `robustness/`.
- "Same cell" is noisy: `places.night_pings_relative_to_home_cell`.
- Partner counts grow with the number of users in the sample.
- The dataset descriptor says the data is intended as a mobility-prediction
  benchmark; see `docs/data_provenance.md`.

## Publication rule (fewer than 10 users)

- Tables with a `users` column: rows with fewer than 10 distinct users are
  dropped or merged. `users` is exact.
- Tables that count pairs: rows have at least 37 pairs (9 users can form only
  36), by merging neighbouring values or dropping the row. Distinct users are
  not listed there.
- Partner histograms have an open top bin and no table or number reports a
  per-user maximum.
- Counts of users between 1 and 9 in `numbers.json` read `"<10"`; counts within
  9 of the total read `">99990"`.
- Partner bands that would describe 1-9 users are merged with a neighbour (for
  example `20+`) in `numbers.json` and `recast_sensitivity.csv`, and blank in the
  side-by-side tables.
- **Not checkable this way:** shares, quantiles and means in `numbers.json`
  (each is over large groups but no per-value user count is kept); the null
  columns (random graphs, not people); `daily_graph_stats.csv`,
  `cumulative_graph_stats.csv` and `ccdf_overlap.csv` summaries over all users
  or all pairs (the overlap CCDF is blanked where fewer than 37 pairs remain);
  differencing between tables, or between headline and robustness, was not
  analysed.

`native_parity.json` records the native-build comparison on the same canonical inputs. See [the reproduction notes](../docs/reproduction.md) for the six settings and how to rerun them.

## numbers.json

| section | content |
|---|---|
| `dataset` | pings, users, days, excluded days, cells, stays, observed bins per user-day, working-day detection |
| `places` | users without a home / work cell, label support, share of observed time per label, agreement with merged-stay input, night pings relative to the home cell |
| `recast` | thresholds, edge counts, users without any stay (zero partners, still counted), partner distributions by class (with `by_p_rnd`), per-class meeting days and overlap, observed vs random graph statistics |
| `meetings` | per class, with the share of co-presence resting on filled half hours; person-weighted: context, routine, hour of day, days without work, non-working days, and `baseline_users_with_this_class`; `pair_weighted` and `crowding` sub-sections |
| `motifs` | shares over all observed user-days (and, labelled, over user-days with a motif), motif subsets, user-days meeting a friend, coverage |

## Dataset and home / work

| file | columns |
|---|---|
| `dataset_cells.csv` (map density) | `x`, `y` grid indices; `lat`, `lon` cell centre (corrected reconstruction, Nagoya area); `pings`; `users`. Cells with fewer than 10 users omitted |
| `dataset_by_day.csv` | `d`; `pings`; `users`; `morning_share_07_09`; `working_day`; `d_mod_7` |
| `dataset_by_slot.csv` | `t`; `pings`; `users`; `hour` |
| `dataset_bins_per_user_day.csv` (sparsity) | `bins_low`, `bins_high` observed half hours in a day; `user_days`; `users` |
| `places_label_support.csv` | `purpose`; `support_days_low`, `support_days_high` nights (home) or weekdays (work) on which the labelled cell was seen; `users` |
| `purpose_by_slot.csv` | `working_day`; `t`; `purpose`; `pings`; `users`; `share` of that slot |

## RECAST

| file | columns |
|---|---|
| `recast_sensitivity.csv` | per `p_rnd` and `class`: `persistence_threshold_days` and `overlap_threshold` (both strictly greater); `edges`; `edge_share`; `share_users_<band>` partners per user (0, 1-4, ... 500+); `merged_bands`, `merged_shares` (adjacent bands that would describe 1-9 users are merged: their own columns are empty and the combined share is here); `p25`, `median`, `p75`, `p90`, `p99`, `median_among_users_with_at_least_one`, `mean` |
| `partners_per_user.csv` (friends per person) | `class`; `partners_low`, `partners_high` (empty = open top); `users`, 0 included |
| `ccdf_persistence.csv` | `meeting_days_low`, `meeting_days_high`; `persistence_high`; `observed_edges`; `null_edges_pooled` (5 replicas); `observed_ccdf`, `null_ccdf` = P(days > `meeting_days_high`) |
| `ccdf_overlap.csv` | `overlap` x; `observed_ccdf`, `null_ccdf` = P(overlap > x) |
| `persistence_overlap_joint.csv` (2x2 diagram) | `meeting_days`; `overlap_bin_low`, `overlap_bin_high`; `edges` (cells under 37 pairs dropped; see `pairs_withheld_from_joint_table`) |
| `daily_graph_stats.csv` | `series` (`observed`, `random_replica_0`); `d`; `edges`; `nodes_with_edges`; `mean_degree`; `median_degree`; `mean_clustering` |
| `cumulative_graph_stats.csv` | same, with `days`: graph of all contacts in the first `days` analysed days |

## Meetings and routine

`context` is the unordered pair of the two sides' labels, e.g. `work-other`.

| file | columns |
|---|---|
| `meetings_by_hour_context.csv` | `class`; `context`; `working_day`; `t`; `hour`; `person_half_hours`; `pair_half_hours`; `users` |
| `meetings_by_routine.csv` | `class` (a class, `baseline: users with <class>`, or `baseline: all users`); `routine`; `work_observed`; `working_day`; `t`; `hour`; `person_half_hours`; `pair_half_hour_sides` (empty for baselines); `users` |
| `meetings_by_cell_occupancy.csv` | `class`; `people_in_cell` observed users in the cell that half hour; `person_half_hours`; `pair_half_hours`; `users` |
| `meeting_days_by_context.csv` | `class`; `context`; `working_day`; `pair_days` (a pair-day counts once in each context it showed); `users` |
| `meeting_days_distribution.csv` | `class`; `meeting_days_low`, `meeting_days_high`; `pairs` |
| `meeting_hours_distribution.csv` | `class`; `meeting_hours_low`, `meeting_hours_high` (empty = open top); `pairs` |
| `pair_dominant_context.csv` | `class`; `dominant_context` with most shared half hours; `tied`; `pairs` |

`routine` values, from the person's own observed day: `at_work`, `at_home`,
`elsewhere_before_work`, `elsewhere_between_work`,
`elsewhere_after_work_before_home`, `elsewhere_after_returning_home`,
`elsewhere_no_work_that_day`, `elsewhere_user_has_no_work_cell`. "Work" here is
the heuristic cell above. Categories are read from the person's stays: "no work
that day" means no stay at the work cell, not that the person did not work.

## Follow-up tables (`src/matched_baseline.py`, needs both runs)

| file | columns |
|---|---|
| `matched_baseline.csv` | `run` (all contacts, crowds removed); `class`; `measure`; `with_partner` share of the person half hours with a partner; `pooled_usual` all stay time of everyone with a partner of the class; `matched_usual` the same person's usual share, averaged over those half hours, within the same half-hour slot and day type for places (person only for the two day measures); `matched_on`; `users` |
| `crowd_label_changes.csv` | `all_contacts`, `crowds_removed` labels (or `no contact`); `pairs` |
| `motif_inferred_home.csv` | for the six patterns of `motif_examples.csv`: `user_days`; `user_days_without_home_stay` (home node added by fastmob, not observed); `share_without_home_stay`; `users` among those days (empty when none) |

Compare with `matched_usual` before stating a gap: the pooled value makes it look
larger. `comparison_any_ping/` was post-processed once to apply the band-merging
rule; its other values are unchanged.

## Motifs

A motif's places are the user's stays of that day (no further filter). Shares are
over **all observed user-days**; `motif_id` -2 = no stay that day, -3 = the user
never has a stay at home so fastmob returns nothing, -1 = more than 6 places.
Columns named `..._with_a_motif` condition on `motif_id >= -1`.

**Home is always a node**, even on days when the user had no stay there: fastmob
starts and ends each day's walk at home. Co-presence now happens only during
stays, so nearly every friend half hour falls at a node of that user-day
(`motifs.friend_copresence_share_at_motif_nodes`); the part missing is users who
never stay at home. Not all of it reaches a published pattern:
`..._in_published_motif_ids` excludes days with more than 6 places, and
`..._at_the_home_node` says how much is at home. A node's tie is "met at this
place at some time that day".

| file | columns |
|---|---|
| `motif_distribution.csv` | `subset`; `motif_id`; `nodes`; `edges` (`from>to`, node 0 = home); `count`; `percentage_of_all_observed_user_days` (of the subset); `percentage_of_user_days_with_a_motif`; `users`. Subsets: `all`, `well_observed` (24+ bins), `working_day`, `non_working_day`, `friend_met`, `user_has_friend_but_not_met`, `user_has_no_friend`, `well_observed_friend_met`, `well_observed_friend_not_met` |
| `motif_social_patterns.csv` | `pattern_id`; `motif_id`; `nodes`; `edges`; `node_roles`; `node_ties` (`none`, `friend`, `bridge`, `acquaintance`; Random counts as none); `user_days`; `users`; `share_of_all_observed_user_days`; `share_of_user_days_with_a_motif`; `working_day_fraction`; `well_observed_fraction` |
| `motif_social_timing.csv` | 100 most frequent patterns: `pattern_id`; `canonical_node`; `tie`; `hour_band`; `routine`; `user_days`; `users` |
| `motif_examples.csv` | most frequent patterns with a friend node, for abstract diagrams |

The motif subsets are not matched on how much of the day was observed. Do not
read differences between them as an effect of friends.

## robustness/: no contacts from crowded cells

Made by `src/robustness.py` (`FF_ROBUSTNESS=1 ./run_all.sh`, or
`uv run python src/robustness.py` once the headline run has left `work/`).

**Rule.** The cap is the 95th percentile of the number of users staying in "my
cell, this half hour", over all stay person half hours (`numbers.json`
`filter`). A (cell, half hour) group above the cap creates no contact for any
member. RECAST is rerun from scratch with its own null and thresholds. Home/work
labels, routine categories and motif stays are unchanged. The cap
counts observed users, so it is a property of this sample, not a real crowd size.
The percentile was chosen after the headline crowding diagnostics had been seen,
so it was not blind to them; it was fixed before any filtered result. Only one
cap was run.

| file | content |
|---|---|
| `headline_vs_robustness.csv` | `metric` (path into `numbers.json`); `headline`; `robustness`. The side-by-side table |
| `crowd_distribution.csv` | `people_in_cell`; `cell_half_hours`, `person_half_hours`, `pair_half_hours` of that size and cumulative shares |
| `numbers.json` | `filter` plus `recast`, `meetings`, `motifs` as above. No `mean_daily_clustering`. Baselines are restricted to stay time that can create contacts |
| other CSVs | as the headline files; no clustering column in the graph statistics |

## comparison_any_ping/ and any_ping_vs_stays.csv

`comparison_any_ping/` holds the frozen outputs of the earlier run in which every
observed ping was presence (consecutive bins in a cell merged, no gap filling, no
two-ping minimum; motifs used visits of 60 minutes or more). It is not rebuilt by
`run_all.sh`; its definitions are those of the commit that added it.
`any_ping_vs_stays.csv` (`metric`, `any_ping`, `stays`, `any_ping_robustness`,
`stays_robustness`) puts the headline metrics side by side. The two robustness
caps are computed on their own presence definitions.
