# /// script
# requires-python = ">=3.12"
# dependencies = ["matplotlib>=3.10", "numpy"]
# ///
"""Blog and slide figures: 16:9, one visual style, PNG (2560x1440) and SVG.

    uv run --no-project src/figures.py            # all figures
    uv run --no-project src/figures.py map        # any of: stay map pipeline aggregate classes

Result figures (nulls partners hours context routine motifs) live in
result_figures.py. The map reads results/dataset_cells.csv (cells with at least 10
users). fig00 and fig02-fig04 are schematics with made-up examples: they contain no results. Stays and meetings
follow src/staydef.py.

Text is at least 13 pt on the 12.8 in canvas, which is 18 px on a 1280 px wide slide
when the figure fills the slide.
"""

from __future__ import annotations

import csv
import json
import subprocess
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.collections import LineCollection, PolyCollection
from matplotlib.colors import LinearSegmentedColormap, LogNorm
from matplotlib.patches import Circle, FancyArrowPatch, FancyBboxPatch, Rectangle

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "figures"
RESULTS = ROOT / "results"
COASTLINE = OUT / "basemap" / "natural_earth_coastline.json"
NE_URL = "https://raw.githubusercontent.com/nvkelso/natural-earth-vector/v5.1.2/geojson/{}.geojson"
NE_LAYERS = ("ne_10m_coastline", "ne_10m_minor_islands_coastline")

# ---- shared style ----------------------------------------------------------
INK, INK2, GRID, AXIS, SURFACE = "#191919", "#666666", "#e7e7e7", "#c2c2c2", "#ffffff"
# RECAST classes: fixed colours in every figure. Random is deliberately gray (noise).
CLASS_COLORS = {"Friends": "#257de0", "Bridges": "#f47230", "Acquaintances": "#00b894", "Random": "#9c9c9c"}
BLUES = ["#dcecfd", "#b6d5f8", "#84b9f3", "#338ced", "#1757ac", "#0a2c5c"]  # one hue, light to dark
W, H, DPI = 12.8, 7.2, 200

plt.rcParams.update(
    {
        "font.family": ["Lato", "DejaVu Sans"],
        "text.color": INK,
        "axes.edgecolor": AXIS,
        "axes.labelcolor": INK2,
        "xtick.color": INK2,
        "ytick.color": INK2,
        "figure.facecolor": SURFACE,
        "savefig.facecolor": SURFACE,
        "svg.fonttype": "path",
        "svg.hashsalt": "fastmob-friendships",
    }
)


def canvas():
    """A 16:9 figure with one full-bleed axes in a 1280 x 720 coordinate system."""
    fig = plt.figure(figsize=(W, H), dpi=DPI)
    ax = fig.add_axes((0, 0, 1, 1))
    ax.set_xlim(0, 1280)
    ax.set_ylim(0, 720)
    ax.axis("off")
    return fig, ax


def title(ax, text, subtitle):
    ax.text(32, 678, text, fontsize=28, fontweight="bold", va="center")
    ax.text(32, 635, subtitle, fontsize=16, color=INK2, va="center")


def box(ax, x, y, w, h, *, edge=AXIS, face=SURFACE, lw=1.5):
    ax.add_patch(
        FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=12", linewidth=lw, edgecolor=edge, facecolor=face)
    )


def arrow(ax, a, b, color=INK2):
    ax.add_patch(FancyArrowPatch(a, b, arrowstyle="-|>", mutation_scale=16, linewidth=1.8, color=color, shrinkA=0, shrinkB=0))


def node(ax, xy, label="", r=17, face=SURFACE, edge=INK, fontsize=13):
    ax.add_patch(Circle(xy, r, facecolor=face, edgecolor=edge, linewidth=1.8, zorder=3))
    if label:
        ax.text(*xy, label, ha="center", va="center", fontsize=fontsize, fontweight="bold", zorder=4)


def save(fig, name):
    OUT.mkdir(exist_ok=True)
    fig.savefig(OUT / f"{name}.png", dpi=DPI)
    fig.savefig(OUT / f"{name}.svg", metadata={"Date": None})
    plt.close(fig)
    print("wrote", OUT / f"{name}.png")


# ---- 1. dataset map --------------------------------------------------------
def coastline(bounds):
    """Natural Earth 10m coastline clipped to the map (downloaded once, then cached)."""
    if not COASTLINE.exists():
        west, east, south, north = bounds
        lines = []
        for layer in NE_LAYERS:
            fetched = subprocess.run(["curl", "-fsSL", "--retry", "3", NE_URL.format(layer)], capture_output=True, check=True)
            features = json.loads(fetched.stdout)["features"]
            for feature in features:
                geometry = feature["geometry"]
                parts = geometry["coordinates"] if geometry["type"] == "MultiLineString" else [geometry["coordinates"]]
                for part in parts:
                    if any(west - 0.1 < x < east + 0.1 and south - 0.1 < y < north + 0.1 for x, y in part):
                        lines.append([[round(x, 5), round(y, 5)] for x, y in part])
        COASTLINE.parent.mkdir(parents=True, exist_ok=True)
        COASTLINE.write_text(json.dumps({"source": "Natural Earth v5.1.2, 1:10m, public domain", "lines": lines}))
    return [np.array(line) for line in json.loads(COASTLINE.read_text())["lines"]]


def dataset_map():
    with open(RESULTS / "dataset_cells.csv") as handle:
        rows = list(csv.DictReader(handle))
    x, y = (np.array([int(r[k]) for r in rows]) for k in ("x", "y"))
    lat, lon, users = (np.array([float(r[k]) for r in rows]) for k in ("lat", "lon", "users"))
    assert users.min() >= 10, "publication rule: at least 10 users per drawn cell"
    # cell size in degrees, from the lattice itself (x runs south-north, y west-east)
    dlat = np.polyfit(x, lat, 1)[0]
    dlon = np.polyfit(y, lon, 1)[0]
    assert dlat > 0 and dlon > 0
    corners = np.array([[-0.5, -0.5], [0.5, -0.5], [0.5, 0.5], [-0.5, 0.5]]) * [dlon, dlat]
    quads = np.stack([lon, lat], axis=1)[:, None, :] + corners[None]
    bounds = (lon.min() - 0.02, lon.max() + 0.02, lat.min() - 0.015, lat.max() + 0.015)
    aspect = 1 / np.cos(np.radians(lat.mean()))

    fig, ax = canvas()
    map_h = 690.0
    map_w = map_h * (bounds[1] - bounds[0]) / ((bounds[3] - bounds[2]) * aspect)
    geo = fig.add_axes((24 / 1280, 15 / 720, map_w / 1280, map_h / 720))
    geo.set_xlim(*bounds[:2])
    geo.set_ylim(*bounds[2:])
    geo.set_xticks([])
    geo.set_yticks([])
    for spine in geo.spines.values():
        spine.set_color(GRID)

    cmap = LinearSegmentedColormap.from_list("blues", BLUES)
    norm = LogNorm(10, 40000)
    cells = PolyCollection(quads, array=users, cmap=cmap, norm=norm, linewidths=0, antialiaseds=False, rasterized=True)
    geo.add_collection(cells)
    geo.add_collection(LineCollection(coastline(bounds), colors="#2b2b2b", linewidths=0.8, zorder=3))

    halo = {"boxstyle": "round,pad=0.25", "facecolor": SURFACE, "edgecolor": "none", "alpha": 0.9}
    geo.plot(136.9066, 35.1815, "o", ms=7, mfc=SURFACE, mec=INK, mew=1.8, zorder=4)
    geo.annotate("Nagoya", (136.9066, 35.1815), (9, 7), textcoords="offset points", fontsize=14, fontweight="bold", bbox=halo, zorder=5)
    for name, place in (("Ise Bay", (136.70, 34.80)), ("Mikawa Bay", (137.09, 34.745))):
        geo.text(*place, name, fontsize=13, style="italic", color=INK2, ha="center", va="center", bbox=halo, zorder=5)
    # 20 km scale bar
    km = 1 / (111.32 * np.cos(np.radians(34.55)))
    x0, y0 = bounds[1] - 0.04 - 20 * km, bounds[2] + 0.04
    geo.plot([x0, x0 + 20 * km], [y0, y0], color=INK, lw=2.5, solid_capstyle="butt", zorder=5)
    geo.text(x0 + 10 * km, y0 + 0.012, "20 km", ha="center", va="bottom", fontsize=13, bbox=halo, zorder=5)

    left = 24 + map_w + 40
    ax.text(left, 654, "Where the data is", fontsize=28, fontweight="bold")
    ax.text(left, 618, "YJMob100K, dataset 1", fontsize=16, color=INK2)
    for i, (big, small) in enumerate(
        [("100,000", "people (mobile phone locations)"), ("75 days", "recorded in 30-minute time bins"), ("500 m", "grid cells")]
    ):
        ax.text(left, 552 - 76 * i, big, fontsize=30, fontweight="bold", color="#1b64be")
        ax.text(left, 524 - 76 * i, small, fontsize=15, color=INK2)

    ax.text(left, 306, "Different people seen in each cell", fontsize=16, fontweight="bold")
    ax.text(left, 280, "All pings, 74 days (day 27 excluded), log scale", fontsize=13, color=INK2)
    bar = fig.add_axes((left / 1280, 244 / 720, 480 / 1280, 22 / 720))
    colorbar = fig.colorbar(cells, cax=bar, orientation="horizontal")
    colorbar.set_ticks([10, 100, 1000, 10000], labels=["10", "100", "1,000", "10,000"])
    colorbar.ax.minorticks_off()
    colorbar.outline.set_visible(False)
    colorbar.ax.tick_params(length=0, labelsize=13)
    ax.text(left, 190, "Blank: cells with fewer than 10 people are not drawn.", fontsize=13, color=INK2)
    credit = (
        "Data: YJMob100K (Yabe et al., 2024), CC BY 4.0.\n"
        "Coastline: Natural Earth (public domain).\n"
        "The release does not name the city. Placement over\n"
        "Nagoya is a reconstruction, not confirmed by the\n"
        "data publisher."
    )
    ax.text(left, 20, credit, fontsize=13, color=INK2, linespacing=1.45, va="bottom")
    save(fig, "fig01_dataset_map")


# ---- 0. the stay rule --------------------------------------------------------
MAX_MISSING_BINS, MIN_PINGS = 2, 2  # as in src/staydef.py
# made-up day: (half-hour slot counted from 07:00, cell)
PERSON_1 = [(0, "A"), (1, "A"), (2, "A"), (4, "B"), (6, "C"), (7, "C"), (10, "C"), (15, "C"), (16, "C"),
            (18, "D"), (19, "E"), (20, "D"), (22, "A"), (23, "A")]  # fmt: skip
PERSON_2 = [(4, "B"), (8, "C"), (9, "C")]


def toy_stays(pings):
    """(first slot, last slot, cell) of the stays in one day of sorted pings."""
    runs: list[list[tuple[int, str]]] = []
    for slot, cell in pings:
        if runs and runs[-1][-1][1] == cell and slot - runs[-1][-1][0] <= MAX_MISSING_BINS + 1:
            runs[-1].append((slot, cell))
        else:
            runs.append([(slot, cell)])
    return [(r[0][0], r[-1][0], r[0][1]) for r in runs if len(r) >= MIN_PINGS]


def stay_rule():
    fig, ax = canvas()
    title(ax, "From pings to stays to meetings", "A made-up day, for illustration only. Each column is one half hour; a letter is a 500 m cell.")
    x0, step = 140, 46
    left = lambda slot: x0 + step * slot
    mid = lambda slot: left(slot) + step / 2
    for hour in range(7, 20):
        x = left(2 * (hour - 7))
        for low, high in ((460, 566), (242, 348)):  # behind the rows only, clear of the notes
            ax.plot([x, x], [low, high], color=GRID, lw=1, zorder=0)
        ax.text(x, 584, f"{hour:02d}:00", fontsize=13, color=INK2, ha="center", va="center")

    one, two = toy_stays(PERSON_1), toy_stays(PERSON_2)
    meetings = [
        (max(a, c), min(b, d), cell) for a, b, cell in one for c, d, other in two if cell == other and max(a, c) <= min(b, d)
    ]
    for first, last, _ in meetings:
        ax.add_patch(Rectangle((left(first), 236), step * (last - first + 1), 322, facecolor="#fbb315", alpha=0.22, linewidth=0, zorder=0))

    def person(label, pings, stays, y_ping, y_stay):
        ax.text(32, y_ping + 14, label, fontsize=16, fontweight="bold", va="center")
        ax.text(32, y_ping - 11, "pings", fontsize=13, color=INK2, va="center")
        ax.text(32, y_stay + 20, "stays", fontsize=13, color=INK2, va="center")
        in_stay = {s for a, b, _ in stays for s in range(a, b + 1)}
        seen = {s for s, _ in pings}
        for slot, cell in pings:
            used = slot in in_stay
            ax.add_patch(
                Circle((mid(slot), y_ping), 16, facecolor="#1757ac" if used else SURFACE, edgecolor="#1757ac" if used else INK2,
                       linewidth=1.8, linestyle="-" if used else (0, (2, 2)), zorder=3)  # fmt: skip
            )
            ax.text(mid(slot), y_ping, cell, fontsize=14, fontweight="bold", color=SURFACE if used else INK2, ha="center", va="center", zorder=4)
        for first, last, cell in stays:
            for slot in range(first, last + 1):
                filled = slot not in seen
                ax.add_patch(
                    Rectangle((left(slot), y_stay), step, 40, facecolor="#b6d5f8" if filled else "#1757ac",
                              edgecolor="#1757ac", linewidth=0, hatch="///" if filled else None, zorder=2)  # fmt: skip
                )
            width = step * (last - first + 1)
            ax.add_patch(Rectangle((left(first), y_stay), width, 40, facecolor="none", edgecolor="#0a2c5c", linewidth=1.8, zorder=3))
            # label the whole bar, or its first pinged part when it has a gap
            end = first
            while end < last and end + 1 in seen:
                end += 1
            centre = (left(first) + left(end + 1)) / 2
            ax.text(centre, y_stay + 20, f"cell {cell}", fontsize=13, fontweight="bold", color=SURFACE, ha="center", va="center", zorder=4)

    def note(x, y, text, ha="center"):
        ax.text(x, y, text, fontsize=13, ha=ha, va="top", linespacing=1.35)

    person("Person 1", PERSON_1, one, 535, 468)
    note(left(0), 456, "3 pings in a row:\none stay", ha="left")
    note(mid(4), 456, "seen once:\nnot a stay")
    note(left(8) + 12, 456, "1 h without pings:\nbridged, counts\nas presence")
    note(left(13) + 2, 456, "2 h gap:\nthe stay\nbreaks")
    note(mid(19), 456, "another cell in\nbetween: no stay")

    person("Person 2", PERSON_2, two, 317, 250)
    note(mid(4), 292, "seen once:\nno meeting")
    first, last, cell = meetings[0]
    assert all(s not in {slot for slot, _ in PERSON_1} for s in range(first, last + 1))
    ax.text(left(last + 1) + 14, 270, f"Meeting: both stays are in cell {cell} at the same time.\nHere Person 1 is only inferred there (the bridged gap).",
            fontsize=14, fontweight="bold", va="center", linespacing=1.4)  # fmt: skip

    box(ax, 32, 36, 604, 166)
    ax.text(52, 174, "Stay", fontsize=18, fontweight="bold", va="center")
    ax.text(52, 150, "One person's successive pings in the same cell, same day,\nno other cell seen in between, at least 2 pings,\n"
            "gaps of at most 1 hour (2 missing half hours).\nTime inside a gap counts as presence.", fontsize=14, va="top", linespacing=1.45)  # fmt: skip
    box(ax, 656, 36, 592, 166)
    ax.text(676, 174, "Meeting (contact)", fontsize=18, fontweight="bold", va="center")
    ax.text(676, 150, "Both people are in a stay in the same cell and the stays\nshare at least one half hour.\n"
            "It is a proxy: nobody saw these two people meet.", fontsize=14, va="top", linespacing=1.45)  # fmt: skip
    # legend for the bars
    for x, face, hatch, label in ((985, "#1757ac", None, "pinged"), (1115, "#b6d5f8", "///", "gap, inferred")):
        ax.add_patch(Rectangle((x, 626), 26, 18, facecolor=face, edgecolor="#1757ac", hatch=hatch, linewidth=1))
        ax.text(x + 34, 635, label, fontsize=13, color=INK2, va="center")
    save(fig, "fig00_stay_rule")


# ---- 2. pipeline -----------------------------------------------------------
def pipeline():
    fig, ax = canvas()
    title(ax, "RECAST: is this contact more than chance?", "Compare the real contact network with a random one built from the same daily activity")
    w, gap = 220, 29
    col = [32 + i * (w + gap) for i in range(5)]

    def step(i, y, head, body, h=186, edge=AXIS):
        box(ax, col[i], y, w, h, edge=edge)
        ax.text(col[i] + w / 2, y + h - 32, head, ha="center", va="center", fontsize=16, fontweight="bold")
        ax.text(col[i] + w / 2, y + (h - 56) / 2, body, ha="center", va="center", fontsize=13, linespacing=1.5)

    ax.text(col[0], 594, "OBSERVED", fontsize=14, fontweight="bold", color=INK2)
    step(0, 388, "Location pings", "who, which\n500 m cell, which\nhalf hour")
    step(1, 388, "Stays", "2+ pings in a row\nin one cell, same\nday, gaps of at\nmost 1 hour; single\nsightings dropped", edge="#1757ac")
    step(2, 388, "Daily graphs", "link two people if\ntheir stays in one\ncell share at least\none half hour")
    step(3, 388, "Aggregate graph", "join all days;\nkeep how many\ndays each pair\nwas linked")
    step(4, 388, "Two features", "regularity:\nshare of days linked\noverlap:\nshared contacts")

    ax.text(col[2] + w / 2 - 16, 359, "RANDOM (same people, links rewired)", fontsize=14, fontweight="bold", color=INK2, ha="right", va="center")
    step(2, 160, "Random days", "new random links\neach day; contacts\nper person kept\non average", h=170)
    step(3, 160, "Random aggregate", "join the random\ndays the same way", h=170)
    step(4, 160, "Two thresholds", "values that at most\n0.1% of random\npairs exceed\n(p_rnd = 0.001)", h=170)

    for i in range(4):
        arrow(ax, (col[i] + w, 481), (col[i + 1], 481))
    for i in (2, 3):
        arrow(ax, (col[i] + w, 245), (col[i + 1], 245))
    # the random days are built from the observed daily graphs
    arrow(ax, (col[2] + w / 2, 388), (col[2] + w / 2, 330))
    ax.plot([col[4] + w / 2] * 2, [388, 366], color=INK2, lw=1.8)
    arrow(ax, (col[4] + w / 2, 366), (col[4] + w / 2, 330))
    ax.text(col[4] + w / 2 + 10, 359, "compare", fontsize=13, color=INK2, va="center")

    # what a contact is, in the free space under the first two columns
    box(ax, col[0], 160, 2 * w + gap, 170, edge="#1757ac")
    ax.text(col[0] + 20, 300, "A link: at least one meeting that day", fontsize=16, fontweight="bold", va="center")
    ax.text(col[0] + 20, 274, "Same 500 m cell, both in a stay, at least one\nhalf hour in common. People only passing\n"
            "through (seen once) do not count.\nA proxy, not a confirmed meeting.", fontsize=13, va="top", linespacing=1.5)  # fmt: skip

    ax.text(32, 89, "Each observed pair\ngets one label", fontsize=15, fontweight="bold", va="center", linespacing=1.4)
    labels = [("Friends", "regular + overlap"), ("Bridges", "regular only"), ("Acquaintances", "overlap only"), ("Random", "neither")]
    centres = []
    for i, (name, rule) in enumerate(labels):
        x = 244 + i * 253
        centres.append(x + 122)
        box(ax, x, 48, 244, 82, edge=CLASS_COLORS[name], lw=2.5)
        ax.add_patch(Circle((x + 24, 106), 9, color=CLASS_COLORS[name]))
        ax.text(x + 44, 106, name, fontsize=17, fontweight="bold", va="center")
        ax.text(x + 18, 72, rule, fontsize=14, color=INK2, va="center")
    ax.plot([col[4] + w / 2] * 2, [160, 146], color=INK2, lw=1.8)
    ax.plot([centres[0], max(centres[-1], col[4] + w / 2)], [146, 146], color=INK2, lw=1.8)
    for x in centres:
        arrow(ax, (x, 146), (x, 131))
    ax.text(32, 20, "Method: Vaz de Melo et al., RECAST (2013, 2015). Stay rule: this analysis.", fontsize=13, color=INK2)
    save(fig, "fig02_recast_pipeline")


# ---- 3. daily graphs -> aggregate ------------------------------------------
PEOPLE = "ABCDEF"
DAYS = [
    [("A", "B"), ("A", "C"), ("B", "C"), ("D", "E")],
    [("A", "B"), ("A", "D"), ("B", "D"), ("E", "F")],
    [("A", "B"), ("B", "C"), ("C", "F")],
]
DAY_STYLES = ["#0e3d7e", "#257de0", "#84b9f3"]  # ordinal: day 1, 2, 3
LAYOUT = {"A": (-0.55, 0.55), "B": (0.55, 0.55), "C": (-1.0, -0.15), "D": (1.0, -0.15), "E": (0.55, -0.85), "F": (-0.55, -0.85)}


def toy_features(a: str, b: str):
    """Persistence and overlap of one toy pair, with RECAST's definitions."""
    edges = {frozenset(e) for day in DAYS for e in day}
    neighbours = {p: {q for e in edges if p in e for q in e if q != p} for p in PEOPLE}
    days = sum(any(frozenset(e) == frozenset((a, b)) for e in day) for day in DAYS)
    shared, either = neighbours[a] & neighbours[b], neighbours[a] | neighbours[b]
    return days, len(shared), len(either), sorted(shared)


def aggregate_figure():
    fig, ax = canvas()
    title(ax, "From daily graphs to one aggregate graph", "Made-up example, six people, three days. A link: their stays in one cell shared a half hour that day.")

    def place(center, sx, sy):
        return {p: (center[0] + sx * x, center[1] + sy * y) for p, (x, y) in LAYOUT.items()}

    for i, day in enumerate(DAYS):
        bottom = 424 - 183 * i
        box(ax, 48, bottom, 330, 170, edge=AXIS)
        ax.text(66, bottom + 144, f"Day {i + 1}", fontsize=16, fontweight="bold", va="center")
        ax.plot([68, 104], [bottom + 122, bottom + 122], color=DAY_STYLES[i], lw=4, solid_capstyle="round")
        xy = place((252, bottom + 99), 100, 82)
        for a, b in day:
            ax.plot(*zip(xy[a], xy[b]), color=DAY_STYLES[i], lw=3, zorder=1)
        for p in PEOPLE:
            node(ax, xy[p], p, r=15, fontsize=13)

    arrow(ax, (400, 330), (468, 330))
    ax.text(434, 354, "join", fontsize=13, color=INK2, ha="center")

    xy = place((666, 350), 166, 175)
    ax.text(656, 578, "Aggregate graph: one line per day linked", fontsize=16, fontweight="bold", ha="center")
    pairs: dict[tuple[str, str], list[int]] = {}
    for i, day in enumerate(DAYS):
        for edge in day:
            pairs.setdefault(tuple(sorted(edge)), []).append(i)
    for (a, b), days in pairs.items():
        p, q = np.array(xy[a]), np.array(xy[b])
        normal = np.array([-(q - p)[1], (q - p)[0]]) / np.linalg.norm(q - p)
        for k, i in enumerate(days):
            shift = normal * 7 * (k - (len(days) - 1) / 2)
            ax.plot(*zip(p + shift, q + shift), color=DAY_STYLES[i], lw=3, zorder=1)
    for p in PEOPLE:
        node(ax, xy[p], p, r=23, fontsize=17)

    left = 892
    days, shared, either, names = toy_features("A", "B")
    box(ax, left, 58, 356, 540, edge=AXIS)
    ax.text(left + 24, 560, "The pair A and B", fontsize=20, fontweight="bold")
    ax.text(left + 24, 508, "Regularity (edge persistence)", fontsize=15, color=INK2)
    ax.text(left + 24, 456, f"{days} / {len(DAYS)} days = {days / len(DAYS):.2f}", fontsize=28, fontweight="bold", color="#1b64be")
    ax.text(left + 24, 390, "Topological overlap", fontsize=15, color=INK2)
    ax.text(left + 24, 338, f"{shared} / {either} = {shared / either:.2f}", fontsize=28, fontweight="bold", color="#1b64be")
    ax.text(
        left + 24, 296,
        f"Shared contacts ({shared}): {', '.join(names)}\n"
        f"All contacts of A or B ({either}):\n"
        "A, B, C, D\n\n"
        "A and B count too, because each\n"
        "is a contact of the other.",
        fontsize=15, va="top", linespacing=1.55,
    )
    ax.text(32, 22, "Illustration only, not data.", fontsize=13, color=INK2)
    save(fig, "fig03_daily_to_aggregate")


# ---- 4. the 2 x 2 classes --------------------------------------------------
def class_diagram():
    fig, ax = canvas()
    title(ax, "Two questions, four kinds of contact", "High = above a value that at most 1 in 1,000 random pairs exceeds")
    threshold = json.loads((RESULTS / "numbers.json").read_text())["recast"]["persistence_threshold_days"]
    x0, y0, w, h, gap = 112, 100, 564, 246, 8
    quads = [
        # name, column (regularity), row (overlap), what it looks like, example
        ("Acquaintances", 0, 1, "Rarely meet, but share many contacts", "e.g. friends of friends"),
        ("Friends", 1, 1, "Meet regularly and share many contacts", "strong on both measures"),
        ("Random", 0, 0, "Rarely meet, few shared contacts", "e.g. in the same area once, by chance"),
        ("Bridges", 1, 0, "Meet regularly, few shared contacts", "e.g. regulars of one area at the same hours"),
    ]
    for name, col, row, what, example in quads:
        x, y = x0 + col * (w + gap), y0 + row * (h + gap)
        color = CLASS_COLORS[name]
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=12", linewidth=0, facecolor=color, alpha=0.11))
        box(ax, x, y, w, h, edge=color, face="none", lw=2.5)
        ax.add_patch(Circle((x + 34, y + h - 42), 11, color=color))
        ax.text(x + 56, y + h - 42, name, fontsize=26, fontweight="bold", va="center")
        ax.text(x + 24, y + h - 92, what, fontsize=17, va="center")
        ax.text(x + 24, y + h - 126, example, fontsize=15, color=INK2, va="center", style="italic")
        # mini picture: the pair (filled), possible common contacts, one tick per day met
        a, b = (x + 70, y + 58), (x + 210, y + 58)
        if row == 1:
            for c in ((x + 140, y + 94), (x + 140, y + 22)):
                for end in (a, b):
                    ax.plot(*zip(end, c), color=AXIS, lw=1.8, zorder=1)
                node(ax, c, r=9)
        ax.plot(*zip(a, b), color=color, lw=4 if col else 2, ls="-" if col else (0, (3, 3)), zorder=2)
        for end in (a, b):
            node(ax, end, r=13, face=color, edge=color)
        # one tick per analysed day; the filled ones are made up, on the right side of the threshold
        met = set(range(2, 74, 6)) if col else {23}
        assert (len(met) > threshold) == bool(col)
        for i in range(74):
            ax.add_patch(Rectangle((x + 274 + 3.6 * i, y + 48), 2.5, 28, linewidth=0, facecolor=color if i in met else AXIS))
        ax.text(x + 274, y + 28, f"met on {len(met)} of 74 days (made up)", fontsize=13, color=INK2, va="center")

    arrow(ax, (x0, 80), (x0 + 2 * w + gap, 80))
    ax.text(x0 + w / 2, 55, "low", fontsize=15, color=INK2, ha="center")
    ax.text(x0 + w * 1.5 + gap, 55, "high", fontsize=15, color=INK2, ha="center")
    ax.text(x0 + w + gap / 2, 30, "Regularity: on how many days do they meet?", fontsize=17, fontweight="bold", ha="center")
    arrow(ax, (84, y0), (84, y0 + 2 * h + gap))
    ax.text(62, y0 + h / 2, "low", fontsize=15, color=INK2, ha="center", va="center", rotation=90)
    ax.text(62, y0 + h * 1.5 + gap, "high", fontsize=15, color=INK2, ha="center", va="center", rotation=90)
    ax.text(28, y0 + h + gap / 2, "Topological overlap: shared contacts?", fontsize=17, fontweight="bold", ha="center", va="center", rotation=90)
    ax.text(1248, 678, "Meet: overlapping stays in one cell", fontsize=13, color=INK2, ha="right", va="center")
    ax.text(1248, 12, f"In this data: regular = more than {threshold} of 74 days.", fontsize=13, color=INK2, ha="right")
    save(fig, "fig04_recast_classes")


FIGURES = {"stay": stay_rule, "map": dataset_map, "pipeline": pipeline, "aggregate": aggregate_figure, "classes": class_diagram}

if __name__ == "__main__":
    from result_figures import RESULT_FIGURES

    everything = FIGURES | RESULT_FIGURES
    for key in sys.argv[1:] or everything:
        everything[key]()
