# Data provenance

## What the input file is

The pipeline reads `yjmob_wgs84_simple.parquet`, which was made outside this
repository from the YJMob100K release (dataset 1: 111,535,175 records, 100,000
users, 75 days, half-hour slots, 500 m grid cells). The release hides the city
and the dates and gives only `uid, d, t, x, y`.

The file adds **reconstructed** values (see
`citybehavex/notebooks/01_yjmob_preparation/01_preprocessing.ipynb`, cell
index 4): a calendar origin for `d = 0`, and latitude and longitude for a grid
placed in the Nagoya area.

## Coordinate correction

The first version of the file had two coordinate errors: the map was mirrored
north-south, and its centre was displaced. **Both are now fixed.** `uid`, `d`,
`t` and `timestamp` are unchanged row for row. The corrected mapping, with `x`,
`y` the release's grid indices and EPSG:2449 metres, is

    east  = -22110 + (y - 85.65036401879962)  * 500 / 1.1
    north =  -98450 + (x - 122.90786348379467) * 500 / 0.9

The two subtracted values are the means of `x` and `y` over all records.
Checked on the corrected file: inverting this formula gives integer indices
from 1 to 200 for all 34,032 cells (largest deviation about 2e-6). The previous
file is kept outside this repository.

The reconstruction is not confirmed by the data publisher.

## What this repository does with it

- `timestamp` is only checked to be consistent with `(d, t)`, then dropped.
  fastmob receives placeholder datetimes starting on an arbitrary Sunday. No
  output carries a calendar date.
- `src/grid.py` recovers `x, y` from the cell coordinates by fitting a regular
  lattice. Cells are numbered by `(x, y)`, so no result other than the published
  cell coordinates depends on which coordinate version is read.
- The only published coordinates are cell centres in
  `results/dataset_cells.csv`, for cells with at least 10 users.
- Day 27 is excluded, as the descriptor advises.

The release's own CSV for dataset 1 was not found on this machine.

## What the sources say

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

  The last two points bear on a study of social ties.
- https://zenodo.org/records/10142719 (CC BY 4.0): downloading means accepting
  that the data is not used unethically, naming "attempts at re-identifying data
  subjects"; the descriptor must be cited.
- https://zenodo.org/records/10836269 (CC BY 4.0): "the name or location of the
  city is not disclosed". No further terms were listed on the page.
- https://arxiv.org/abs/2506.05611 argues that this dataset's geographic frame
  and calendar can be recovered and that users can then be singled out.

## Repository history

Earlier commits in this repository contain a table with the first, uncorrected coordinates. The current results use the corrected mapping.
