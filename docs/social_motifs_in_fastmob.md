# Adding social-annotated motifs to fastmob

What this repo does by hand (`src/motifs.py`, `src/routine.py`) and how it could
become a library feature. Nothing in fastmob was modified.

## What is missing today

| Need | Today |
|---|---|
| Which place is which node of a motif | `daily_motifs` returns only `(uid, date, motif_id)` |
| Attributes on nodes (role, ties met there) | only `purpose`, used to find home, then discarded |
| Where and when two users were co-present | RECAST builds daily edges and drops cell and time |
| Decoding a `motif_id` into edges | no helper in the core package |

Consequence here: the walk and the canonical relabelling had to be rebuilt in
polars and checked against `motif_id` on every user-day, and every co-presence
had to be recomputed with a self-join.

## Proposed API

```python
# 1. Node mapping (useful on its own, no social dependency)
motifs, nodes = daily_motifs(visits, return_nodes=True)
# nodes: uid, date, node (canonical index, 0 = home), location_id, purpose

# 2. Co-presence with place and time, in fastmob.social
contacts = co_presence_events_from_staypoints(staypoints, global_locations,
                                              min_minutes_for_encounter=5)
# contacts: uid_a, uid_b, location_id, started_at, finished_at

# 3. Composition
result = recast_from_staypoints(staypoints, global_locations)
social = social_motifs(
    staypoints, user_locations,               # same location ids as global_locations
    ties=result,                              # any (uid_a, uid_b, label) table
    contacts=contacts,
    priority=("Friends", "Bridges", "Acquaintances"),
)
# social: uid, date, motif_id, social_motif_id, node_roles, node_ties
social_motif_distribution(social, min_users=10)   # aggregated, rare patterns withheld
```

`ties` should accept a plain edge table so the feature is not tied to RECAST.
`motif_id` stays unchanged so existing literature mappings keep working;
`social_motif_id` separates the same shape with different annotations.

## Kernel

In `fastmob-core/src/measures/individual/motifs.rs`:

- `compute_day` already holds the `nodes` array (home first). Return it.
- `canonical_adjacency_mask` keeps only the best mask. Keep the permutation too,
  and take an optional per-node attribute code: maximise the mask, then take the
  smallest attribute vector among the tied permutations (the rule used in
  `src/motifs.py::canonical`). With at most 6 nodes this is at most 120
  permutations; cache on `(n, adjacency, attributes)` as `motif_cache` does today.
- Attributes arrive as one `u16` per visit row (like `purpose`), OR-ed per node,
  so the social part is only an input column and the kernel stays generic.

In `fastmob-core/src/social/co_presence_network.rs`:

- `event_graphs` already finds every overlapping pair per (day, location). A
  sibling can emit `(a, b, location, start, end)` instead of inserting into a set.
- At city scale the full table is large (here about 330 million pair half-hours),
  so offer a streaming aggregation: given a sorted tie table, OR the tie bits per
  `(uid, location, date)` inside the kernel and never materialise the pairs.
  That is the only part `social_motifs` needs.

## Tests

- Node mapping: rebuild each motif from `nodes` plus the walk and get the same
  `motif_id`; include the overnight-closure and home-bleed cases.
- Relabelling invariance: permuting location ids or row order never changes
  `social_motif_id`.
- Symmetric shapes with different annotations (home to A and home to B, a friend
  at one of them) give one pattern whichever place holds the friend.
- Annotation changes `social_motif_id` and leaves `motif_id` unchanged.
- Contacts: pairs aggregated by day equal `temporal_graph_from_staypoints` edges;
  days per pair equal `edge_persistence * time_steps` (both checked in this repo).
- Midnight, minimum-overlap boundary, timezone-aware input, more than 6 places,
  users without a home visit.
- pandas and polars give identical output.

## Effort (rough)

| Step | Estimate |
|---|---|
| Node mapping and `motif_id` decoder, with tests | 1 day |
| Attribute-aware canonical form in the kernel | 1 day |
| Co-presence events and streaming aggregation | 2 to 3 days |
| `social_motifs` API, docs, benchmarks | 1 to 2 days |
| Total | about 1 to 1.5 weeks |

Step 1 is worth doing first by itself.

## Open design questions

- Should a stay that crosses midnight count in both days? Today it counts only on
  its start date; changing it alters existing motif results.
- Should stay construction (gap cap, minimum pings) be part of `daily_motifs`?
  On a 500 m cell trace most user-days exceed 6 nodes if every visited cell is
  passed in.
- Publishing: annotated patterns are far more identifying than plain motifs, so a
  `min_users` suppression default is advisable.
