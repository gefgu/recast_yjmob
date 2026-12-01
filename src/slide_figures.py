# /// script
# requires-python = ">=3.12"
# dependencies = ["matplotlib>=3.10", "numpy"]
# ///
"""Chart-only figures for the talk: titles, notes and footnotes live in the slide HTML.

    uv run --no-project src/slide_figures.py [OUTPUT_DIR]

Each figure is drawn at the size, in slide pixels, that it takes on a 1280 x 720
slide (100 px per inch), so a 14 pt label is about 19 px on screen.
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.collections import LineCollection, PolyCollection
from matplotlib.colors import LinearSegmentedColormap, LogNorm
from matplotlib.patches import Circle, Rectangle

import figures as F
import result_figures as R

OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else F.OUT / "slides"


def new(w, h):
    return plt.figure(figsize=(w / 100, h / 100), dpi=200)


def full(fig, w, h):
    ax = fig.add_axes((0, 0, 1, 1))
    ax.set_xlim(0, w)
    ax.set_ylim(0, h)
    ax.axis("off")
    return ax


def axes(fig, x, y, w, h, *, grid="y"):
    W, H = fig.get_size_inches() * 100
    ax = fig.add_axes((x / W, y / H, w / W, h / H))
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(F.AXIS)
    ax.tick_params(length=0, labelsize=13)
    if grid:
        ax.grid(axis=grid, color=F.GRID, lw=1)
        ax.set_axisbelow(True)
    return ax


def save(fig, name):
    OUT.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT / f"{name}.png", dpi=200)
    plt.close(fig)
    print("wrote", OUT / f"{name}.png")


def dataset_map():
    with open(F.RESULTS / "dataset_cells.csv") as handle:
        rows = list(csv.DictReader(handle))
    x, y = (np.array([int(r[k]) for r in rows]) for k in ("x", "y"))
    lat, lon, users = (np.array([float(r[k]) for r in rows]) for k in ("lat", "lon", "users"))
    assert users.min() >= 10
    dlat, dlon = np.polyfit(x, lat, 1)[0], np.polyfit(y, lon, 1)[0]
    corners = np.array([[-0.5, -0.5], [0.5, -0.5], [0.5, 0.5], [-0.5, 0.5]]) * [dlon, dlat]
    quads = np.stack([lon, lat], axis=1)[:, None, :] + corners[None]
    bounds = (lon.min() - 0.02, lon.max() + 0.02, lat.min() - 0.015, lat.max() + 0.015)
    aspect = 1 / np.cos(np.radians(lat.mean()))
    h = 716.0
    w = h * (bounds[1] - bounds[0]) / ((bounds[3] - bounds[2]) * aspect)
    fig = new(w + 4, h + 4)
    geo = fig.add_axes((2 / (w + 4), 2 / (h + 4), w / (w + 4), h / (h + 4)))
    geo.set_xlim(*bounds[:2])
    geo.set_ylim(*bounds[2:])
    geo.set_xticks([])
    geo.set_yticks([])
    for spine in geo.spines.values():
        spine.set_color(F.GRID)
    cmap = LinearSegmentedColormap.from_list("blues", F.BLUES)
    geo.add_collection(PolyCollection(quads, array=users, cmap=cmap, norm=LogNorm(10, 40000), linewidths=0, antialiaseds=False))
    geo.add_collection(LineCollection(F.coastline(bounds), colors="#2b2b2b", linewidths=0.8, zorder=3))
    halo = {"boxstyle": "round,pad=0.25", "facecolor": F.SURFACE, "edgecolor": "none", "alpha": 0.9}
    geo.plot(136.9066, 35.1815, "o", ms=7, mfc=F.SURFACE, mec=F.INK, mew=1.8, zorder=4)
    geo.annotate("Nagoya", (136.9066, 35.1815), (9, 7), textcoords="offset points", fontsize=14, fontweight="bold", bbox=halo, zorder=5)
    for name, place in (("Ise Bay", (136.70, 34.80)), ("Mikawa Bay", (137.09, 34.745))):
        geo.text(*place, name, fontsize=12, style="italic", color=F.INK2, ha="center", va="center", bbox=halo, zorder=5)
    km = 1 / (111.32 * np.cos(np.radians(34.55)))
    x0, y0 = bounds[1] - 0.05 - 20 * km, bounds[2] + 0.04
    geo.plot([x0, x0 + 20 * km], [y0, y0], color=F.INK, lw=2.5, solid_capstyle="butt", zorder=5)
    geo.text(x0 + 10 * km, y0 + 0.014, "20 km", ha="center", va="bottom", fontsize=12, bbox=halo, zorder=5)
    save(fig, "map")


def stay_rule():
    """The made-up day: two people, pings, stays, one meeting."""
    W, H = 1180, 340
    fig = new(W, H)
    ax = full(fig, W, H)
    x0, step = 106, 43.4
    left = lambda slot: x0 + step * slot
    mid = lambda slot: left(slot) + step / 2
    for hour in range(7, 20):
        ax.text(left(2 * (hour - 7)), 328, f"{hour:02d}:00", fontsize=12, color=F.INK2, ha="center", va="center")
    one, two = F.toy_stays(F.PERSON_1), F.toy_stays(F.PERSON_2)
    meetings = [(max(a, c), min(b, d)) for a, b, cell in one for c, d, o in two if cell == o and max(a, c) <= min(b, d)]
    for first, last in meetings:
        ax.add_patch(Rectangle((left(first), 36), step * (last - first + 1), 272, facecolor="#fbb315", alpha=0.22, lw=0, zorder=0))

    def person(label, pings, stays, y_ping, y_stay):
        ax.text(0, (y_ping + y_stay + 30) / 2, label, fontsize=14, fontweight="bold", va="center")
        in_stay = {s for a, b, _ in stays for s in range(a, b + 1)}
        seen = {s for s, _ in pings}
        for slot, cell in pings:
            used = slot in in_stay
            ax.add_patch(Circle((mid(slot), y_ping), 15, facecolor="#1757ac" if used else F.SURFACE,
                                edgecolor="#1757ac" if used else F.INK2, lw=1.8, ls="-" if used else (0, (2, 2)), zorder=3))  # fmt: skip
            ax.text(mid(slot), y_ping, cell, fontsize=13, fontweight="bold", color=F.SURFACE if used else F.INK2, ha="center", va="center", zorder=4)
        for first, last, cell in stays:
            for slot in range(first, last + 1):
                filled = slot not in seen
                ax.add_patch(Rectangle((left(slot), y_stay), step, 30, facecolor="#b6d5f8" if filled else "#1757ac",
                                       edgecolor="#1757ac", lw=0, hatch="///" if filled else None, zorder=2))  # fmt: skip
            ax.add_patch(Rectangle((left(first), y_stay), step * (last - first + 1), 30, facecolor="none", edgecolor="#0a2c5c", lw=1.8, zorder=3))
            end = first
            while end < last and end + 1 in seen:
                end += 1
            ax.text((left(first) + left(end + 1)) / 2, y_stay + 15, f"cell {cell}", fontsize=12, fontweight="bold", color=F.SURFACE, ha="center", va="center", zorder=4)

    def note(x, y, text, ha="center"):
        ax.text(x, y, text, fontsize=12, ha=ha, va="top", linespacing=1.3)

    person("Person 1", F.PERSON_1, one, 290, 238)
    note(left(0), 228, "3 pings in a row:\none stay", ha="left")
    note(mid(4), 228, "seen once:\nnot a stay")
    note(left(8) + 12, 228, "1 h without pings:\ncounts as\npresence")
    note(left(13) + 2, 228, "2 h gap:\nthe stay\nbreaks")
    note(mid(19), 228, "another cell in\nbetween: no stay")
    person("Person 2", F.PERSON_2, two, 98, 46)
    note(mid(4), 74, "seen once:\nno meeting")
    ax.text(left(meetings[0][1] + 1) + 14, 61, "Meeting: both stays in cell C at the same time", fontsize=14, fontweight="bold", va="center")
    for x, face, hatch, label in ((820, "#1757ac", None, "pinged"), (960, "#b6d5f8", "///", "gap, inferred")):
        ax.add_patch(Rectangle((x, 2), 24, 16, facecolor=face, edgecolor="#1757ac", hatch=hatch, lw=1))
        ax.text(x + 32, 10, label, fontsize=12, color=F.INK2, va="center")
    save(fig, "stay_rule")


def aggregate(*, random=False):
    W, H = 760, 460
    days = (
        [("A", "D"), ("B", "C"), ("C", "E"), ("D", "F")],
        [("A", "B"), ("A", "E"), ("B", "D"), ("C", "F")],
        [("A", "C"), ("B", "E"), ("C", "D"), ("E", "F")],
    ) if random else F.DAYS
    styles = ("#414956", "#707a88", "#a7b0be") if random else F.DAY_STYLES
    fig = new(W, H)
    ax = full(fig, W, H)

    def place(center, sx, sy):
        return {p: (center[0] + sx * x, center[1] + sy * y) for p, (x, y) in F.LAYOUT.items()}

    for i, day in enumerate(days):
        bottom = 314 - 156 * i
        F.box(ax, 2, bottom, 280, 144)
        ax.text(14, bottom + 122, f"Day {i + 1}", fontsize=13, fontweight="bold", va="center")
        ax.plot([16, 46], [bottom + 102] * 2, color=styles[i], lw=4, solid_capstyle="round")
        xy = place((172, bottom + 84), 86, 66)
        for a, b in day:
            ax.plot(*zip(xy[a], xy[b]), color=styles[i], lw=3, zorder=1)
        for p in F.PEOPLE:
            F.node(ax, xy[p], p, r=14, fontsize=12)
    F.arrow(ax, (298, 228), (360, 228))
    ax.text(329, 248, "join", fontsize=13, color=F.INK2, ha="center")
    xy = place((562, 248), 170, 165)
    ax.text(562, 438, "Random aggregate" if random else "Aggregate: one line per day linked", fontsize=14, fontweight="bold", ha="center")
    pairs = {}
    for i, day in enumerate(days):
        for edge in day:
            pairs.setdefault(tuple(sorted(edge)), []).append(i)
    for (a, b), edge_days in pairs.items():
        p, q = np.array(xy[a]), np.array(xy[b])
        normal = np.array([-(q - p)[1], (q - p)[0]]) / np.linalg.norm(q - p)
        for k, i in enumerate(edge_days):
            shift = normal * 7 * (k - (len(edge_days) - 1) / 2)
            ax.plot(*zip(p + shift, q + shift), color=styles[i], lw=3, zorder=1)
    for p in F.PEOPLE:
        F.node(ax, xy[p], p, r=22, fontsize=16)
    save(fig, "random-aggregate" if random else "aggregate")


def null_vs_observed():
    recast = R.numbers()["recast"]
    days_thr, overlap_thr = recast["persistence_threshold_days"], recast["overlap_threshold"]
    persistence, overlap = R.table("ccdf_persistence.csv"), R.table("ccdf_overlap.csv")
    fig = new(1180, 430)
    left, right = axes(fig, 85, 62, 480, 325), axes(fig, 680, 62, 480, 325)
    for color, column in ((R.FRIEND, "observed_ccdf"), (R.USUAL, "null_ccdf")):
        x = [0] + [int(r["meeting_days_high"]) for r in persistence]
        y = [100.0] + [100 * float(r[column]) for r in persistence]
        left.step(*zip(*[(a, b) for a, b in zip(x, y) if b > 0]), where="post", color=color, lw=2.5)
        right.plot(*zip(*[(float(r["overlap"]), 100 * float(r[column])) for r in overlap if r[column] and float(r[column]) > 0]), color=color, lw=2.5)
    for panel, threshold, top, name in ((left, days_thr, 66, "Regularity: pairs meeting on more than x days"), (right, overlap_thr, 0.6, "Overlap: pairs with overlap above x")):
        panel.set_yscale("log")
        panel.set_ylim(1e-4, 150)
        panel.set_yticks([100, 10, 1, 0.1, 0.01, 0.001, 0.0001], ["100%", "10%", "1%", "0.1%", "0.01%", "0.001%", "0.0001%"])
        panel.minorticks_off()
        panel.set_xlim(0, top)
        panel.tick_params(axis="x", pad=8)
        panel.axvline(threshold, color=F.INK, lw=1.5, ls=(0, (4, 3)))
        panel.axhline(0.1, color=F.INK2, lw=1, ls=(0, (1, 3)))
        panel.set_title(name, fontsize=14, fontweight="bold", loc="left", pad=14)
    left.text(days_thr + 1.2, 40, f"threshold: more\nthan {days_thr} days", fontsize=12, va="center")
    right.text(overlap_thr + 0.012, 40, f"threshold: overlap\nabove {overlap_thr:.3f}", fontsize=12, va="center")
    left.set_xlabel("days on which the pair met (of 74)", fontsize=13)
    right.set_xlabel("topological overlap of the pair", fontsize=13)
    save(fig, "nulls")


def friends():
    head, capped = R.friend_rows(R.RESULTS), R.friend_rows(R.CAPPED)
    fig = new(1180, 320)
    x = np.arange(len(R.BANDS))

    def bars(panel, series, width, name):
        for i, (values, color, labelled, label) in enumerate(series):
            offset = (i - (len(series) - 1) / 2) * width
            panel.bar(x + offset, values, width * 0.9, color=color, lw=0, label=label)
            if labelled:
                for xi, v in zip(x, values):
                    panel.text(xi + offset, v + 0.8, "0" if v == 0 else "<1" if v < 1 else f"{v:.0f}", fontsize=12, ha="center", va="bottom")
        panel.set_xticks(x, ["none", "1-4", "5-19", "20-99", "100-499", "500+"])
        panel.set_ylim(0, 52)
        R.percent_axis(panel.yaxis, [0, 10, 20, 30, 40, 50])
        panel.set_xlabel("number of friends", fontsize=12)
        panel.set_title(name, fontsize=14, fontweight="bold", loc="left", pad=10)
        panel.legend(frameon=False, fontsize=11, loc="upper right")

    bars(axes(fig, 60, 55, 520, 225), [(head[0.01][0], R.P_COLORS[0.01], False, "p_rnd 0.01"), (head[0.001][0], R.P_COLORS[0.001], True, "0.001 (main)"),
                                       (head[0.0001][0], R.P_COLORS[0.0001], False, "0.0001")], 0.29, "Change the setting p_rnd")  # fmt: skip
    bars(axes(fig, 650, 55, 520, 225), [(head[0.001][0], R.FRIEND, True, "all contacts"), (capped[0.001][0], R.REMOVED, True, "crowded cells removed")],
         0.42, "Remove crowded cells (p_rnd 0.001)")  # fmt: skip
    save(fig, "friends")


def hours():
    head, capped = R.routine_tally(R.RESULTS), R.routine_tally(R.CAPPED)

    def curve(tally, name, day):
        return np.array([100 * tally[name, "day", day, h] / tally[name, "day", day] for h in range(24)])

    fig = new(1180, 320)
    for i, (day, name) in enumerate((("true", "Working days"), ("false", "Other days"))):
        panel = axes(fig, 50 + i * 600, 35, 510, 245)
        panel.plot(range(24), curve(head, R.BASE, day), color=R.USUAL, lw=3, label="everyone's usual")
        panel.plot(range(24), curve(head, "Friends", day), color=R.FRIEND, lw=3, label="with a friend")
        panel.plot(range(24), curve(capped, "Friends", day), color=R.REMOVED, lw=2.5, ls=(0, (3, 2)), label="with a friend, crowds removed")
        panel.set_xlim(0, 23)
        panel.tick_params(axis="x", pad=8)
        panel.set_ylim(0, 11.5)
        R.percent_axis(panel.yaxis, [0, 2, 4, 6, 8])
        panel.set_xticks([0, 4, 8, 12, 16, 20, 23], ["00h", "04h", "08h", "12h", "16h", "20h", "23h"], fontsize=12)
        panel.set_title(name, fontsize=14, fontweight="bold", loc="left", pad=8)
        if i == 0:
            panel.legend(frameon=False, fontsize=11, loc="upper left")
    save(fig, "hours")


def context():
    values = R.matched()
    fig = new(770, 400)
    panel = axes(fig, 50, 40, 715, 300)
    x = np.arange(3)
    width = 0.205
    series = [("all contacts", 0, R.FRIEND, "with a friend"), ("all contacts", 2, R.USUAL, "same people's usual"),
              ("crowds removed", 0, R.REMOVED, "with a friend, crowds removed"), ("crowds removed", 2, R.USUAL_LIGHT, "their usual, crowds removed")]  # fmt: skip
    for i, (run, index, color, label) in enumerate(series):
        offset = (i - 1.5) * width + (i // 2 - 0.5) * 0.05
        heights = [values[run, "Friends", place][index] for place in ("at_home", "at_work", "neither_home_nor_work")]
        panel.bar(x + offset, heights, width * 0.94, color=color, lw=0, label=label)
        for xi, v in zip(x, heights):
            panel.text(xi + offset, v + 0.8, f"{v:.0f}", fontsize=13, ha="center", va="bottom", fontweight="bold" if index == 0 else "normal")
    panel.set_xticks(x, ["at home", "at the work cell", "neither home nor work"])
    panel.tick_params(axis="x", labelsize=13)
    panel.set_ylim(0, 52)
    R.percent_axis(panel.yaxis, [0, 10, 20, 30, 40, 50])
    panel.legend(frameon=False, fontsize=11, ncol=2, loc="lower left", bbox_to_anchor=(0, 1.02))
    save(fig, "context")

def shared_motif_node():
    """A schematic shared work-cell encounter between two home-anchored motifs."""
    fig = new(380, 330)
    ax = full(fig, 380, 330)
    home_a, home_b, other, work = (53, 205), (327, 205), (327, 105), (190, 155)
    for start, end, color in ((home_a, work, "#154d91"), (home_b, work, R.FRIEND), (work, other, R.FRIEND)):
        ax.annotate("", end, start, arrowprops={"arrowstyle": "<->", "lw": 2.4, "color": color, "shrinkA": 18, "shrinkB": 18})
    for point, label in ((home_a, "H₁"), (home_b, "H₂"), (other, "O₂"), (work, "W")):
        F.node(ax, point, label, face="#c7dffc" if point == work else F.SURFACE, fontsize=13)
    ax.text(18, 276, "Person 1", color="#154d91", fontweight="bold")
    ax.text(362, 276, "Person 2", color=R.FRIEND, ha="right", fontweight="bold")
    ax.text(190, 45, "Shared work cell\nSame half-hour", ha="center", fontweight="bold")
    save(fig, "shared-motif-node")


if __name__ == "__main__":
    for draw in (dataset_map, stay_rule, aggregate, null_vs_observed, friends, hours, context, shared_motif_node):
        draw()
    aggregate(random=True)
