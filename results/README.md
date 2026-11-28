# results/

Aggregates only. No file has a user identifier, and no row is a trace.
Rebuild with `YJMOB_PATH=... ./run_all.sh` from the repository root.

## Reading the numbers

- A **meeting** is two users in the same 500 m cell in the same 30-minute bin.
  It is a proxy for co-presence. Nobody observed two people meeting.
- A **contact** (edge) is a pair with at least one meeting in 75 days.
- **Friends / Bridges / Acquaintances / Random** are RECAST's labels for contacts
  (persistence and topological overlap above or below the random-null
  thresholds). They are not surveyed friendships. A "Friend" can be a regular
  co-worker or neighbour who is never spoken to.
- **home / work / other** are fastmob's heuristic labels of a user's cells.
  "work" means the most-occupied weekday 08:00-18:00 cell that is not home, so
  students and people without a job also get one.
- **meeting days** = distinct days with a meeting (= persistence x 75).
  **meeting hours** = shared half hours x 0.5.
- **pair_bins** counts one per pair per shared half hour. **person_bins** counts
  one per participant, so each meeting is seen from both sides.
- **t** is the half-hour slot 0-47 in local clock time; **d** the day index 0-74.
- **working_day** is derived from the data (share of the day's pings in
  07:00-09:00 above 0.11), not from a calendar.
- Privacy: map cells seen by fewer than 10 users are withheld; motif rows
  describing fewer than 10 users are withheld.

## numbers.json

Headline values, one section per stage.

| section | content |
|---|---|
| `dataset` | pings, users, days, occupied cells, merged stays, median observed bins per user-day, working-day detection |
| `places` | users with a home / work cell, label support, share of observed time per label, agreement with merged-stay input, how often night pings are in or next to the home cell |
| `recast` | thresholds, edge counts, per-user partner statistics by class (including zeros), per-class meeting days and overlap, observed vs random aggregate and daily graph statistics |
| `meetings` | per class: meeting days and hours, context shares, routine shares, shares on non-working days, partner counts among users who have any, share of links held by the top 1% of users, crowding and spatial concentration of meetings; the all-observed-time baseline |
| `motifs` | places per day, motif subsets, share of user-days with a friend meeting, coverage and withheld shares |

## Dataset

| file | columns |
|---|---|
| `dataset_cells.csv` (map density) | `lat`, `lon` cell centre; `pings`; `users` distinct users. Cells with fewer than 10 users omitted. Coordinates come from the input file |
| `dataset_by_day.csv` | `d`; `pings`; `users`; `morning_share_07_09`; `working_day`; `d_mod_7` |
| `dataset_by_slot.csv` | `t`; `pings`; `hour` |
| `dataset_bins_per_user_day.csv` (sparsity) | `bins` observed half hours in a day; `user_days` |

## Home / work

| file | columns |
|---|---|
| `places_label_support.csv` | `purpose`; `support_days` nights (home, 22:00-06:00) or weekdays (work, 08:00-18:00) on which the labelled cell was seen; `users` |
| `purpose_by_slot.csv` | `working_day`; `t`; `purpose`; `pings`; `share` of that slot |

## RECAST

| file | columns |
|---|---|
| `recast_sensitivity.csv` | one row per `p_rnd` and `class`: `persistence_threshold_days` (a pair is persistent when its meeting days are strictly greater), `overlap_threshold` (strictly greater), `edges`, `edge_share`, `users_with_zero`, `share_with_zero`, `mean_per_user`, `p25`, `median`, `p75`, `p90`, `p99`, `max` partners per user. `p_rnd`=0.001 is the main result |
| `partners_per_user.csv` (friends per person) | `class`; `partners` number of partners; `users` how many users have that number, 0 included |
| `ccdf_persistence.csv` (observed vs null) | `meeting_days` x; `persistence` x/75; `observed_edges` with exactly x days; `null_edges_pooled` same over 5 random replicas; `observed_ccdf`, `null_ccdf` = P(days > x) |
| `ccdf_overlap.csv` | `overlap` x (0 and a log grid); `observed_ccdf`, `null_ccdf` = P(overlap > x) |
| `persistence_overlap_joint.csv` (2x2 diagram) | `meeting_days`; `overlap_bin_low`, `overlap_bin_high` (log bins, the first starts at 0); `edges` |
| `daily_graph_stats.csv` (daily graphs) | `series` (`observed`, `random_replica_0`); `d`; `edges`; `nodes_with_edges`; `mean_degree`; `median_degree`; `mean_clustering` over all users |
| `cumulative_graph_stats.csv` (aggregate graph) | same columns, with `days`: graph of all contacts in the first `days` days |

## Meetings and routine

| file | columns |
|---|---|
| `meetings_by_hour_context.csv` | `class`; `context` unordered pair of the two sides' labels (e.g. `work-other`); `working_day`; `t`; `hour`; `pair_bins` |
| `meeting_days_by_context.csv` | `class`; `context`; `working_day`; `pair_days` (a pair-day counts once in each context it showed, so rows can add to more than the pair-days) |
| `pair_dominant_context.csv` | `class`; `dominant_context` with most shared half hours; `tied` (ties go to the first of home-home, home-work, home-other, work-work, work-other, other-other); `pairs` |
| `meeting_days_distribution.csv` | `class`; `meeting_days`; `pairs` |
| `meeting_hours_distribution.csv` | `class`; `meeting_hours`; `pairs` |
| `meetings_by_cell_occupancy.csv` | `class`; `people_in_cell` observed users in that cell and half hour (both members included); `pair_bins` |
| `meetings_by_routine.csv` | `class` (or `All observed time (baseline)`: every observed half hour of every user); `routine`; `work_observed` (that user-day had a work-cell bin); `working_day`; `t`; `person_bins` |

`routine` values, from one person's own observed day: `at_work`, `at_home`,
`elsewhere_before_work`, `elsewhere_between_work`,
`elsewhere_after_work_before_home` (after the last work bin, no home bin since),
`elsewhere_after_returning_home`, `elsewhere_no_work_that_day`,
`elsewhere_user_has_no_work_cell`. "No work that day" means none was observed;
with sparse data some of those days did include work.

Compare meeting shares with the baseline before saying that meetings
concentrate somewhere: most patterns partly reflect when people are observed.

## Motifs

Computed on stops only: visits of at least 60 minutes (two consecutive bins),
cut at midnight. User-days without any stop are absent.

| file | columns |
|---|---|
| `motif_distribution.csv` | `subset`; `motif_id` (fastmob's id, -1 = more than 6 places); `nodes`; `edges` as `from>to` list, node 0 = home; `count` user-days; `percentage` within the subset; `users`. Subsets: `all`, `well_observed` (24+ bins), `working_day`, `non_working_day`, `friend_met`, `user_has_friend_but_not_met`, `user_has_no_friend`, `well_observed_friend_met`, `well_observed_friend_not_met`, `all_cells_no_dwell_filter` (every visited cell is a node) |
| `motif_social_patterns.csv` | `pattern_id` (rank by frequency); `motif_id`; `nodes`; `edges`; `node_roles` per node, `\|`-separated, node order as in `edges`; `node_ties` strongest class met at that place that day (`none`, `friend`, `bridge`, `acquaintance`; Random counts as none); `user_days`; `users`; `share_of_all_user_days`; `working_day_fraction`; `well_observed_fraction` |
| `motif_social_timing.csv` | for the 100 most frequent patterns: `pattern_id`; `canonical_node`; `tie` (`friend`, else `bridge`); `hour_band`; `routine`; `user_days` with such a meeting; `users` (rows with fewer than 10 users omitted) |
| `motif_examples.csv` | the most frequent patterns with a friend node, for abstract diagrams |

The motif subsets are not matched on how much of the day was observed, and a day
with more observations has both more places and more chances to meet someone.
Do not read differences between them as an effect of friends.
