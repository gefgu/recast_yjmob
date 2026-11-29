# Blog suggestions: "How to find friendships in the city?"

Suggestions only; the wording of the draft stays yours. Sentences in "Possible
wording" are offers, not edits. Sources were checked on 2026-11-28 and 29. Numbers
come from the stay-based run in `results/` (commit 3cd2b64) and the follow-up
tables made by `src/matched_baseline.py`; anything quoted from an earlier run or an
earlier version of this file is stale.

## Read first: two things the sources say about this dataset

The data descriptor (Yabe et al., 2024) states, verbatim:

- "this dataset should not be used for understanding the social dynamics at the
  POI scale, such as the analysis of social segregation"
- "intended to serve the scientific community as a benchmark data for human
  mobility prediction tasks, not for urban science or human behavioral studies."

A blog post about friendships is a behavioural study. Using the data is your
call, but a reader who knows the dataset may raise it. Possible wording, near the
dataset paragraph or in a "limitations" paragraph:

> The authors released this data as a benchmark for mobility prediction and
> advise against behavioural studies with it, so read what follows as a
> demonstration of the method, not as facts about the city's social life.

## The meeting definition (new, and different from your draft)

Your draft says contacts are "same cell same 30-min bin". The analysis now asks
for more:

- **Stay:** one person's successive pings in the same 500 m cell, on the same day,
  with no other cell seen in between, gaps of at most 1 hour (2 missing half
  hours), and at least 2 pings. Time inside a gap counts as presence.
- **Meeting (contact):** both people are in a stay in the same cell and the stays
  share at least one half hour. A single sighting no longer counts.
- The same stays drive RECAST and the motifs. Home and work are still guessed from
  all pings.

Possible wording, where the daily graph is introduced:

> We first turn pings into stays: at least two pings in a row in the same cell,
> with at most an hour between them. Two people are in contact if their stays in
> the same cell overlap for at least one half hour. People seen only once while
> passing do not count.

Say also that this stay rule is a choice of this analysis, not part of RECAST, and
that results depend on it. Two things a reader should know: part of the "presence"
is inferred (the filled gaps), and requiring two pings favours places where people
stay and phones report often. Figure `fig00_stay_rule` shows the rule.

## Findings sentences you could use

Two runs are quoted throughout. **All contacts** is the main run. **Crowds
removed** creates no contact in cells holding more than 9 people in a half hour
(`results/robustness/`); that drops 5% of stay time but 42% of pair half hours.
Quote a finding with both, or not at all.

### How the method sees the data

- Possible wording: "Only 29% of pings fall inside a stay, and 70% of observed
  person-days have at least one."
- Possible wording: "About 15% of stay time is inferred: half hours without a
  ping, between two pings in the same cell."
- Worth one limitation sentence: "Stays lean towards home and work: those two are
  64% of stay time but 35% of all pings."
- "In this run, a pair is regular if it meets on more than 3 of the 74 days, and
  overlapping above 0.078; at most one random pair in a thousand does either."
  Replaces the draft's 0.17. Crowds removed: more than 2 days and 0.012.

### How many friends (fig06)

- Possible wording: "There is no single number. Depending on the settings tried,
  the median person has anywhere from 1 to 24 RECAST friends."

| p_rnd | All contacts: median (with none) | Crowds removed: median (with none) |
|---|---|---|
| 0.01 | 11 (13%) | 24 (2%) |
| 0.001 (main) | 4 (30%) | 12 (8%) |
| 0.0001 | 1 (46%) | 12 (8%) |

- **Not even the same pairs.** At p_rnd 0.001, only 61% of friend pairs are still
  friends with crowds removed; 28% no longer have any contact and 11% become
  acquaintances. Of the friend pairs found with crowds removed, 48% were friends
  before (`results/crowd_label_changes.csv`).
- Removing crowds also nearly erases **Bridges** (228,976 pairs to 2,809). Do not
  build a story on familiar strangers from this data.

### Where and when (fig07, fig08, fig09)

"Same people" is the fair comparison: for each half hour with a friend nearby, the
same person's usual share in the same half hour of the day and type of day (for
the two day rows, the same person only). "Everyone" pools all stay time of people
with a friend and makes the gaps look larger.

| Share of the time with a friend there | All contacts: with friend / same people / everyone | Crowds removed: with friend / same people / everyone |
|---|---|---|
| at the work cell | 43 / 38 / 27% | 34 / 31 / 25% |
| neither home nor work cell | 16 / 24 / 33% | 20 / 27 / 35% |
| at home | 41 / 38 / 40% | 46 / 43 / 40% |
| on non-working days | 21 / 27 / 30% | 25 / 29 / 31% |
| on days with no work stay | 36 / 44 / 48% | 43 / 48 / 51% |

- Possible wording: "Of the time with a RECAST friend in the same cell, 43% falls
  at the person's work cell; the same people, at the same hours, are there 38% of
  the time (34% against 31% with crowds removed)."
- Possible wording: "Time with friends falls less on places that are neither home
  nor work: 16% against 24% for the same people (20% against 27%)."
- Possible wording: "It also falls less on days off: 21% against 27% (25% against
  29%)."

Say these with them:

- **Partly built into the method.** Friends must meet on more than 3 days, which
  favours places people return to. Read the table as "where this kind of tie shows
  up", not as "what friendship does to people". These shares describe time; they
  do not say any one person changes behaviour.
- **The gaps are a few points**, 3 to 8 against the same people.
- **Acquaintances and work.** With all contacts, pairs labelled acquaintances also
  show a work excess (43% against 26% for everyone, 40% for the same people). With
  crowds removed it is gone (27% against 25% for everyone, 28% for the same
  people), while friends keep a small one (34% against 31%).
- **Home** is about 3 points above the same people's usual in both runs. It is
  small, and against everyone it is 1 point in one run and 6 in the other, so it
  is not a headline.
- "Work" is the most frequent weekday daytime cell, not a checked workplace.
- The last row partly repeats the first: time at the work cell can only fall on a
  day with a work stay.

Do **not** claim:

- **After work.** Time elsewhere after work and before home is 3% with a friend
  against 4% for everyone (both runs). Between work stays it is about 2% against
  2%. The draft's "people see each other after work or during work breaks" is
  **not supported**. (These routine categories were not matched person by person.)
- **Working-day daytime.** 08h-17h holds 62% of friend time on working days
  against 52% for everyone, but 54% against 51% with crowds removed: most of the
  excess comes from crowded cells.
- **Days off, by hour.** The differences are small (evening 18h-24h: 26% against
  24%; crowds removed 28% against 24%).
- **The shape of the curves near midnight.** Stays are cut at midnight, which
  pulls down the first and last hours.
- **"Friends meet on more days than random pairs."** True by construction.

### Observed against random (fig05)

- Possible wording: "Real pairs repeat and share contacts far more than pairs in
  the random graphs." Add at once: "the random graphs ignore geography, so part
  of that gap is just neighbours being neighbours."

### Daily motifs (fig10)

Two things to know before writing:

- The denominator is **person-days with a daily pattern**: observed person-days
  with at least one stay, from people who have a stay at home at some time, with
  at most 6 places. It is not all person-days.
- **The home node is often not observed.** fastmob starts and ends every daily
  motif at home. In the home-work pattern with the friend at work, no stay at home
  was observed on 86% of those days (88% crowds removed); in the home-other
  pattern with the friend at the other place, on 83% (85%). Do not describe these
  as observed trips from home and back. fig10 draws that home dashed
  (`results/motif_inferred_home.csv`).

Possible wording:

- "On 43% of person-days with a daily pattern, a friend was staying at one of its
  places (60% with crowds removed)."
- "The most frequent pattern with a friend has the friend at the work cell (home,
  which is mostly assumed, then work): 7.6% of those person-days. Next is a day
  whose only observed stays are at home, with a friend in the same cell: 7.1%."
  Add: "With crowds removed the order flips (11.0% home only, 8.8% work)."
- In the home-work pattern the friend is at the work cell mostly between 11h and
  17h (71% of those days; 6h-11h 52%). Hour columns have unequal widths.
- "A friend at home" means a friend's stay in the same 500 m cell as your guessed
  home. It is not a visit: it may be a neighbour.
- Do not compare days with and without friends as an effect of friendship; the
  groups are not matched on how much of the day was observed.

### Two more limitations worth one sentence each

- Only 45% of night pings fall in the guessed home cell (72% within one cell), so
  "same cell" is noisy.
- Counts grow with the number of people in the sample.

## 1. Sources for each (CITE)

### Friendship and well-being

| Source | What it supports | What it does not |
|---|---|---|
| Pezirkianidis, Galanaki, Raftopoulou, Moraitou, Stalikas (2023). Adult friendship and wellbeing: A systematic review with practical implications. *Frontiers in Psychology* 14:1059057. https://pmc.ncbi.nlm.nih.gov/articles/PMC9902704/ (doi:10.3389/fpsyg.2023.1059057) | Adult friendship predicts or is positively correlated with well-being (38 studies) | Mostly not causal; the review lists gaps |
| Holt-Lunstad, Smith, Layton (2010). Social Relationships and Mortality Risk: A Meta-analytic Review. *PLoS Medicine* 7(7):e1000316. https://journals.plos.org/plosmedicine/article?id=10.1371/journal.pmed.1000316 | Stronger social relationships go with about 50% higher odds of survival (148 studies) | About social relationships in general, not friendship alone |

Use the first for "friendships ... influence your well being". Add the second only
if you widen the phrase to "social ties".

### Friendship and routine: places, times, activities, thought

No single source covers all four, and most evidence is similarity between friends,
which is not the same as influence.

| Part of the sentence | Source | Strength |
|---|---|---|
| places you go | Cho, Myers, Leskovec (2011). Friendship and mobility: user movement in location-based social networks. KDD, 1082-1090. https://doi.org/10.1145/2020408.2020579 | Abstract: social relationships "can explain about 10% to 30% of all human movement", periodic behaviour 50% to 70%; the social effect is on long-distance travel more than short. Abstract read through https://api.openalex.org/works/doi:10.1145/2020408.2020579 (the ACM page refused access; full text not read) |
| (similarity in places and hours) | Toole, Herrera-Yaqüe, Schneider, González (2015). Coupling human mobility and social ties. *J. R. Soc. Interface* 12:20141128. https://pmc.ncbi.nlm.nih.gov/articles/PMC4387518/ | Only that people in regular phone contact visit more similar places than strangers, with hourly patterns that differ by kind of tie. It does not show that friends change where or when you go |
| activities (one narrow case) | Maturo, Cunningham (2013). Influence of Friends on Children's Physical Activity: A Review. *American Journal of Public Health* 103(7):e23-e38. https://pmc.ncbi.nlm.nih.gov/articles/PMC3682627/ | Only that children's physical activity goes with their friends' activity and encouragement. Not evidence about "the activities you do" in general; the authors say most studies did not isolate influence |
| what you think (political views only) | Lazer, Rubineau, Chetkovich, Katz, Neblo (2010). The Coevolution of Networks and Political Attitudes. *Political Communication* 27(3):248-274. https://democracyinstitute.osu.edu/publication-and-resources/coevolution-networks-and-political-attitudes | Only that political views moved toward those of associates in the group studied. It does not support "what you think" in general. Full text not read (project page and bibliographic record only) |

Two points about your sentence:

- "but most importantly, your routine": none of these ranks routine above
  well-being. As your opinion it needs no citation; as a fact it is unsupported.
  Cho et al. in fact find periodic habit explains much more movement than social
  ties.
- The sources do not carry the whole sentence. Possible wording that they can:
  "Friendships go together with well-being; people who are in contact tend to
  visit similar places; and there is some evidence that friends' political views
  rub off."

### RECAST

- Journal version: Vaz de Melo, Viana, Fiore, Jaffrès-Runser, Le Mouël,
  Loureiro, Addepalli, Chen (2015). RECAST: Telling apart social and random
  relationships in dynamic networks. *Performance Evaluation* 87:19-36.
  https://doi.org/10.1016/j.peva.2015.01.005 (bibliographic record checked; the
  journal full text was **not** opened).
- Conference version, full text read: Vaz de Melo, Viana, Fiore, Jaffrès-Runser,
  Le Mouël, Loureiro (2013). MSWiM '13, 327-334.
  https://inria.hal.science/hal-00881804/document
- Everything said about the method below comes from the conference version.

### YJMob100K

Yabe, Tsubouchi, Shimizu, Sekimoto, Sezaki, Moro, Pentland (2024). YJMob100K:
City-scale and longitudinal dataset of anonymized human mobility trajectories.
*Scientific Data* 11:397. https://pmc.ncbi.nlm.nih.gov/articles/PMC11026376/
(doi:10.1038/s41597-024-03237-9)

The download record https://zenodo.org/records/10142719 (CC BY 4.0) asks users to
cite the descriptor in its preprint form: Yabe et al. (2023), Metropolitan scale
and longitudinal dataset of anonymized human mobility trajectories,
arXiv:2307.03401, https://arxiv.org/abs/2307.03401 . Cite it together with the
journal article. The record also forbids unethical use, naming "attempts at
re-identifying data subjects". Say "CC BY 4.0" wherever the map appears (fig01
does).

### The Nagoya identification

- Primary, **peer reviewed**: Pintér, G. (2024). Revealing urban area from mobile
  positioning data. *Scientific Reports* 14:30948.
  https://doi.org/10.1038/s41598-024-82006-5 . States: "The urban area was
  identified as the Nagoya metropolitan area including Mikawa Bay and Ise Bay."
  (Text read in the copy at
  https://unipub.lib.uni-corvinus.hu/10723/1/s41598-024-82006-5.pdf .)
- Second, a **preprint**: Mishra, Cunche, Arcolezi (2025, revised 2026). How Tough
  Is Location Anonymization? Re-identifying 100K Real-User Trajectories in Japan.
  arXiv:2506.05611. https://arxiv.org/abs/2506.05611 . Also arrives at Nagoya.
- The data publisher has not confirmed the city.
- Citing Pintér for the city is enough. The second paper is about singling out
  users; cite it only if you want to discuss privacy.

Possible wording: "The city is not disclosed, but an independent study places it
in the Nagoya metropolitan area (Pintér, 2024)."

### Fastkit-Mobility

The documentation asks for this citation
(https://gefgu.github.io/fastmob/about/#cite-fastkit-mobility):

> Santos, G. H., Viana, A. C., Pappalardo, L., Silva, T. H. (2026).
> Fastkit-Mobility: A High-Performance, DataFrame-Agnostic Library for Mobility
> Analysis. NetMob 2026, Niterói, Brazil. HAL hal-05755990.
> https://inria.hal.science/hal-05755990

The version used here is `fastmob` 0.3.4 (https://pypi.org/project/fastmob/0.3.4/,
https://github.com/gefgu/fastmob). The README itself does not carry the citation;
you may want to add it there.

### Optional: privacy of CDR and bus card data

Your draft calls these "privacy preserving". That is the claim most likely to be
challenged. de Montjoye, Hidalgo, Verleysen, Blondel (2013). Unique in the Crowd:
The privacy bounds of human mobility. *Scientific Reports* 3:1376.
https://doi.org/10.1038/srep01376 (abstract read via Europe PMC): with hourly,
antenna-level data, four points identify 95% of individuals. It is about mobile
phone data only; it says nothing about bus card transactions.

### Not verified / not searched

- "Social networks like Instagram ... data is expensive, has privacy issues,
  noise and bias": no source was looked for (the draft has no CITE there). Keep it
  as your view or ask for one.
- "Bus card transactions and CDR are more accessible, general": **unverified**, no
  source found or searched. Access to CDR usually needs an agreement with an
  operator, so "more accessible" may be disputed.

## 2. Factual corrections

1. **Random graphs: not two alternatives.** The paper describes RND (rewire one
   graph) and T-RND (apply RND to each daily graph, then aggregate), and its
   classifier uses T-RND. `fastmob` does T-RND. Each person's daily number of
   contacts is preserved **in expectation** (on average), not exactly.
   Possible wording: "For comparison, rewire each day's graph at random, keeping
   everyone's number of contacts on average, then join the random days."
2. **"joins daily graphs into one (multi-edges)".** In the paper the aggregate
   graph is the union of the daily graphs (one edge per pair); persistence is then
   counted over the daily graphs. `fastmob` also returns one edge per pair with
   its persistence. "Multi-edges" works as a picture (fig03 draws it so), but not
   as a description of the stored graph.
3. **Regularity** is called *edge persistence*: the share of days on which the
   pair has a contact. Your definition is right; naming it helps readers find it.
4. **Topological overlap** is a Jaccard index: shared neighbours divided by all
   neighbours of either person, in the aggregate graph. "Ratio of shared
   neighbours" does not say ratio to what.
5. **The 0.17 threshold is not yours.** It is the paper's example for the
   Dartmouth campus data. In this run the thresholds are more than 3 of 74 days
   and overlap above 0.078; or keep 0.17 and say "in the paper's campus
   example".
6. **Thresholds are strict:** a pair is high only if it is above the threshold.
   For `p_rnd = 1e-3`, say "**at most** one in a thousand random pairs is higher":
   days are whole numbers, so for the day threshold the real share is lower.
7. **The contact definition is outdated** (see "The meeting definition" above):
   "same cell same 30-min bin" should become overlapping stays. It remains a
   proxy: overlapping stays in a 500 m cell do not show that two people met or saw
   each other. Say it once, early. "Friends" is
   RECAST's label; the paper itself notes it uses the word for ties that are
   strong in regularity and similarity, not for affection.
8. **Days:** the dataset has 75; the analysis uses 74, because the descriptor
   advises: "We advise data users to exclude day 27 from the analysis."
9. **Data type:** this dataset is neither bus card nor CDR data. It is mobile
   phone location data from Yahoo Japan Corporation (now LY Corporation). A
   bridging sentence would help: the same method applies to any "who was where,
   when" table.
10. **Names:** "Vaz de Melo et al." (not "Melo"); "YJMob100K".
11. **Install:** the package is `fastmob` on PyPI and in `import`; the library is
    Fastkit-Mobility. In a notebook: `!pip install fastmob==0.3.4` on its own
    line.
12. **Code fence:** the draft opens a ```` ```python ```` block and never closes
    it.
13. **"see each other after work or during work breaks"** is not supported by
    the results (see "Do not claim" above). A short stop seen only once does not
    count, so brief breaks elsewhere can also be missed.
14. **"researchers found it was Nagoya":** "inferred" is safer than "found".
15. **"bridges (familiar strangers)":** this is the paper's own example (people
    who meet every day, such as commuters, without knowing each other). Under the
    stay rule, people who only pass each other mostly drop out, so a commute
    example fits less well here. If you keep the term, attribute it to the paper.
    Possible wording: "bridges (regulars of the same area who share few
    contacts)". fig04 uses "regulars of one area at the same hours".

## 3. Optional edits

- State the question the post answers up front: how many, how often, doing what,
  and where in the day.
- The planner example (an old plaza) is a good hook. Return to it at the end, and
  note that 500 m cells cannot tell the plaza from the block around it (see the
  descriptor's point-of-interest warning above).
- Add a short "limitations" paragraph: co-presence proxy; sparse data; the stay
  rule (inferred gap time, single sightings dropped); random graphs have no geography, so neighbours may look like ties; counts depend on
  `p_rnd` and on how many users are in the sample; guessed home and work.
- Mention that only aggregates are shown, never one person's trace.
- Title: "How to find friendships in the city? And why you should even try" reads
  well as title plus subtitle.

## 4. Where figures and snippets go

| After the draft's part about | Insert | Caption idea |
|---|---|---|
| the dataset ("PICTURE FROM DATASET") | `figures/fig01_dataset_map` | People seen per 500 m cell, all pings. Cells with fewer than 10 people are blank. Data: YJMob100K, CC BY 4.0; coastline: Natural Earth |
| "RECAST separates random encounters..." | `figures/fig02_recast_pipeline` | The method on one page |
| "builds a daily graph (... contacts = ...)" | `figures/fig00_stay_rule` | Made-up day: what counts as a stay and a meeting |
| "joins daily graphs into one" | `figures/fig03_daily_to_aggregate` | Toy example, not data |
| "Both above: friends; ..." | `figures/fig04_recast_classes` | Four kinds of contact |
| "Apply with open-source Fastkit-Mobility" | `snippets/01_stays_and_cells.py` (builds stays with the rule above), then `snippets/02_recast.py` | Say that the data in the snippets is synthetic |
| activities during meetings | `snippets/03_home_work.py` | Includes the stay-splitting pitfall |
| "thresholds", "Parameter p_rnd" | `figures/fig05_null_vs_observed` | Observed against random; the random graphs ignore geography |
| "how many friends" | `figures/fig06_friends_per_person` | The count depends on the settings |
| "how much they meet" | `figures/fig07_meetings_by_hour` | Hour of day, against usual time |
| "what they do together" | `figures/fig08_meetings_by_context` | Where the person is; activities are only home / work / other |
| "how friendship fits routines" | `figures/fig09_meetings_in_routine` | |
| motifs | `snippets/04_daily_motifs.py`, then `figures/fig10_social_motifs` | The social marking is this analysis's code, not a `fastmob` call. Say that the dashed home is assumed |

For the single "(Full code snippet)", `snippets/02_recast.py` runs on its own,
but its synthetic input is already a table of stays. A reader who starts from
pings needs the stay step from `snippets/01_stays_and_cells.py` first, so showing
01 then 02 is more faithful. The stay rule is written with Polars in those
snippets, not provided by `fastmob`; do not describe it as a library feature. All
four snippets exited without error after the rule change. Do not quote their
printed numbers as findings.

### Optional snippet: show that the count moves

Place after `snippets/02_recast.py`; it reuses its `stays` and `cells`. It was
run that way, on the synthetic data, without error.

```python
for p_rnd in (1e-2, 1e-3, 1e-4):
    r = recast_from_staypoints(
        Staypoints(stays, uid_col="uid"), Locations(cells, scope="global", scheme="external"),
        min_minutes_for_encounter=30, p_rnd=p_rnd, random_replicates=5, seed=42,
    )
    friend = r.class_names.to_numpy(zero_copy_only=False) == "Friends"
    ends = np.concatenate([r.source_users.to_numpy()[friend], r.target_users.to_numpy()[friend]])
    per_person = np.bincount(ends, minlength=1000)
    print(p_rnd, "median friends:", np.median(per_person), "share with none:", (per_person == 0).mean())
```

Two wording notes for the draft's list of "cool stats": "what they do together"
promises more than the data has (only home / work / other, guessed), so "where
you are when they are around" is safer; and "how much they meet" per pair is
fixed in part by the friend rule itself, so show hours of the day instead.

Map caveats for the caption or text: the coordinates are a reconstruction, and
the drawn cells are placed by that reconstruction.

Rebuild all figures with `uv run --no-project src/figures.py`; the numbers in
fig05 to fig10 are read from `results/` each time.

Figures are 2560 x 1440 PNG, with SVG beside each. Text is sized to be read when
a figure fills a 16:9 slide; each figure has its own title, so give it a slide of
its own without a second heading. In a narrow blog column, let them open full
size.
