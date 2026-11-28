# Data provenance (internal: read before publishing anything)

## What the input file is

The pipeline reads `yjmob_wgs84_simple.parquet`, which was made outside this
repository from the YJMob100K release (dataset 1: 111,535,175 records, 100,000
users, 75 days, half-hour slots, 500 m grid cells). The release hides the city
and the dates and gives only `uid, d, t, x, y`.

The file was produced by
`citybehavex/notebooks/01_yjmob_preparation/01_preprocessing.ipynb`
(cell index 4), which **reconstructs what the release hides**:

1. a specific calendar date is assigned to `d = 0`, giving timestamps;
2. the grid is reoriented with `x_oriented = y` and `y_oriented = -x`;
3. both axes are centred on their means over all records and rescaled by factors
   1.1 and 0.9 to undo a presumed distortion;
4. the result is anchored at fixed coordinates in a national projected reference
   system and reprojected to latitude and longitude.

The notebook was not edited. The constants are not repeated here.

**Orientation caveat** (from the analysis critic, not verified by the
implementer): the coordinates are mirrored north-south by the `y_oriented = -x`
step, with a possible offset of about 6 km. Do not draw the input coordinates on
a map as if they were correct.

## What this repository does with it

- `timestamp` is only checked to be consistent with `(d, t)`, then dropped.
  fastmob receives placeholder datetimes starting on an arbitrary Sunday.
- `lat`, `lon` are used only in `work/` (private). `src/grid.py` recovers the
  release's `x, y` indices (1-200) by fitting a regular lattice, with no
  geographic constants. This was checked once against the exact inverse of the
  notebook transform: the two differ by a constant equal to the mean `x` and
  mean `y` of the records, to six decimals.
- Published tables carry only `x, y` and day indices.
- Day 27 is excluded.

The release's own CSV for dataset 1 was not found on this machine; running from
it would remove the reconstruction step altogether and is recommended.

## Terms and cautions from the sources

Quotations were retrieved through an automated page reader; check them against
the pages before relying on them.

- Data descriptor, https://www.nature.com/articles/s41597-024-03237-9
  - neither the city nor the exact date and time of the observations are
    disclosed;
  - on day 27: "We advise data users to exclude day 27 from the analysis.";
  - limitation: the data "should not be used for understanding the social
    dynamics at the POI scale";
  - it is described as intended to serve as a benchmark for human mobility
    prediction.

  The last two points bear directly on a study of friendships.
- https://zenodo.org/records/10142719 (CC BY 4.0): downloading means accepting
  that the data is not used unethically, naming "attempts at re-identifying data
  subjects"; the descriptor must be cited.
- https://zenodo.org/records/10836269 (CC BY 4.0): "the name or location of the
  city is not disclosed". No further terms were listed on the page.
- https://arxiv.org/abs/2506.05611 argues that this dataset's geographic frame
  and calendar can be recovered and that users can then be singled out.

## Consequences

- Do not publish the city, coordinates, calendar dates, holiday or event matches,
  or a basemap. Use grid indices and day indices.
- The reconstruction goes against the release's intent even though this
  repository's outputs do not use it. The owner should decide whether to keep
  using that file.
- Git history: earlier local commits contained a table with reconstructed
  coordinates and code with the calendar origin. See the repository log; nothing
  was ever pushed.
