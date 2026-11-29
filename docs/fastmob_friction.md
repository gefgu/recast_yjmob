# Where using fastmob was not simple

fastmob 0.3.4 from PyPI. Compared with the local source tree, the Python files
used here (`social/`, `motifs.py`, `_activity.py`, `Staypoints`, `Locations`)
differ only in docstrings, formatting and import order. The compiled kernels
were not compared.

`uv run python docs/friction_repros.py` reproduces the items marked **[R]** on
synthetic data. Sizes quoted as "full run" are the 100,000-user dataset.

## Silent behaviour that can change results

### 1. `identify` credits a whole stay to the hour it starts **[R: snippets/03_home_work.py]**
`identify_locations` computes a duration and multiplies it by whether
`started_at` falls at night (or on a weekday daytime). A home stay from 18:00 to
08:00 earns no night time; in the snippet the gym visited at 22:00 becomes
"home" and the real home "other".
Workaround: one staypoint per 30-min ping (`src/places.py`). On the real data
(unbroken runs of pings against 30-min pieces) the two inputs disagree on the home or work cell of about 2% of users
(`numbers.json`, `places.merged_stay_input_comparison`), small here only because
sparse data rarely yields long unbroken runs.
Suggestion: split each interval at the window boundaries inside the function.

### 2. Anyone with one weekday daytime visit has a "work" place **[R]**
"work" is simply the most frequent weekday daytime cell other than home.
There is no minimum support, so almost every user gets one, including people with
no job. Also there is no option for holidays, and the weekday test needs real
dates, which many released datasets hide.
Suggestion: `min_work_days`, and an explicit working-day column or calendar.

### 3. RECAST days are UTC days, also for timezone-aware input **[R]**
Documented in the module docstring, but easy to miss. Naive local timestamps
give local days. The same clock times tagged as UTC+5 are cut at 05:00 local:
one meeting becomes two days, which directly inflates persistence.
`daily_motifs` does the opposite (strips the zone and keeps local clock time),
so the two disagree on what a day is.
Suggestion: same convention everywhere, or a `day_timezone` argument and a warning.

### 4. `daily_motifs` drops users whose visits never include home **[R]**
The home anchor is looked up among the visits passed in, not in `Locations`.
With filtered or sparse input every day of such a user disappears with no
warning. Found because the rebuilt node mapping returned more days than fastmob.

### 5. An overnight stay counts only on its start date **[R]**
The next day does not contain the place the user was still at that morning.
Workaround: cut visits at midnight (`src/motifs.py`).

### 6. Every visit is a node **[measured]**
On a 500 m cell trace most user-days have more than six distinct cells and get
`motif_id = -1` if every visited cell is passed in (`numbers.json`,
`motifs.every_visited_cell_as_node_share_more_than_6_places`). The caller has to
decide what a stay is first; nothing in the motifs documentation says so.

## Missing pieces that had to be built here

### 7. Two location catalogues, no bridge **[R]**
RECAST needs global `Locations`; home/work needs user-scoped `Locations`. To use
the same places for both, the `(uid, location_id)` table was built by hand
(`src/fm.py::user_locations`). `generate_user_locations` re-clusters from
coordinates and cannot take existing cell ids.
Suggestion: `global_locations.per_user(staypoints)`.

### 8. No node-to-place mapping from `daily_motifs`, no `motif_id` decoder **[R]**
Needed to put anything on a node. The walk and canonical form were rebuilt and
checked against `motif_id` on every user-day. `motif_id` packs the node count
above bit 36; nothing in the core package turns it back into edges.
See `social_motifs_in_fastmob.md`.

### 9. RECAST does not say when or where a pair met
The result has persistence, overlap and class per pair. Meeting hours, time of
day and place required re-deriving all co-presence with a per-day self-join
(`src/routine.py`), then asserting that its day counts equal fastmob's
persistence.

### 10. No cheap way to get null distributions or to vary `p_rnd`
`recast_from_staypoints` returns only the two thresholds, so each `p_rnd` is a
full rerun. `validate_recast_from_staypoints` returns the null arrays but keeps
all replicas in memory and also computes clustering curves for the observed,
random and random-only graphs; at this size it was not attempted.
Workaround: `temporal_graph_from_staypoints` + `t_rnd` + own aggregation +
`topological_overlap`, one replica at a time; thresholds are asserted equal to
fastmob's.
Suggestion: return a histogram of the null distributions with the result.

### 11. No public aggregation of a `RecastTemporalGraph`
`co_presence_graph_from_staypoints` aggregates only graphs it builds from
staypoints. For the random replicas this repo calls the private
`fastmob._core.recast_aggregate_event_graphs`.

## Smaller things

- **12.** `Staypoints.generate_daily_motifs` documents `locations` as a "Global
  catalogue" and then rejects it, requiring user-scoped Locations. **[R]**
- **13.** `min_minutes_for_encounter` defaults to 5, but with 30-min bins every
  value from 1 to 30 gives the same graph and 31 needs two consecutive bins. **[R]**
  The input resolution deserves a line in the docs.
- **14.** There is no helper to build stays from gridded pings (same cell id,
  gap cap, minimum number of pings), so `src/staydef.py` does it.
  `stay_locations` works from coordinates with radius and duration rules and was
  not used. The obvious `finished_at = next ping` (used in
  `benchmarks/social_recast_yjmob.py`) invents co-presence across any gap.
- **15.** `generate_global_locations` offers only H3. Using the dataset's own
  cells means building `Locations(..., scheme="external")` by hand, which works.

## Scale

- **16.** Memory of `recast_from_staypoints` grows with the number of contacts.
  Measured process peaks (inputs included): 10k users about 3 GiB, 25k about
  7 GiB, 50k about 19 GiB, 100k users (174 million contacts) 62 to 67 GiB over two runs and 21 to 22
  minutes on 32 cores. The five null replicas run concurrently with no option to
  run fewer at once, trading time for memory. It fits on this 89 GiB machine
  with little to spare. An earlier fastmob benchmark with stretched stays ran
  out of memory on this dataset.
- **17.** `clustering_coefficients` and `topological_overlap` are the slow part
  at this density (mean aggregate degree about 3,500 observed, 5,400 random):
  the diagnostics outside the classifier took about 75 minutes.
