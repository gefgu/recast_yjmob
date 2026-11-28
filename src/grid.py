"""Recover the dataset's 200 x 200 grid indices from the input file's cell centres.

The input file carries one coordinate pair per grid cell. Publishable outputs use
only the grid indices (x, y in 1..200, the dataset's own convention), so they
are rebuilt here by fitting a regular lattice, with no geographic constants.

Orientation follows the transform that produced the input file (see
docs/data_provenance.md): y grows with longitude, x grows as latitude falls.
"""

from __future__ import annotations

import numpy as np

SIZE = 200


def _lattice_axis(primary: np.ndarray, secondary: np.ndarray) -> np.ndarray:
    """0-based lattice index along ``primary``, allowing slight projection curvature."""
    index = np.rint((primary - primary.min()) / np.ptp(primary) * (SIZE - 1))
    p = (primary - primary.mean()) / primary.std()
    s = (secondary - secondary.mean()) / secondary.std()
    design = np.stack([np.ones_like(p), p, s, p * s, p * p, s * s, p * s * s, s * p * p, p**3, s**3], axis=1)
    for _ in range(50):
        coefficients, *_ = np.linalg.lstsq(design, index, rcond=None)
        fitted = design @ coefficients
        updated = np.rint(fitted - fitted.min())
        if np.array_equal(updated, index):
            break
        index = updated
    residual = np.abs(fitted - np.rint(fitted - np.median(fitted - index)) - np.median(fitted - index))
    assert residual.max() < 0.2, f"cells do not sit on a lattice (max residual {residual.max():.3f})"
    assert index.min() == 0 and index.max() == SIZE - 1, "lattice does not span the 200 cells"
    return index.astype(np.int64)


def grid_indices(lat: np.ndarray, lon: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    # a degree of longitude shrinks with latitude; correct before looking for columns
    east = (lon - lon.mean()) * np.cos(np.radians(lat)) / np.cos(np.radians(lat.mean()))
    column = _lattice_axis(east, lat)
    row = _lattice_axis(lat, east)
    x, y = SIZE - row, column + 1
    assert len(np.unique(x * 1000 + y)) == len(x), "two cells map to the same grid index"
    return x.astype(np.uint16), y.astype(np.uint16)
