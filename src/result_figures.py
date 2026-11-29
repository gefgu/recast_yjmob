"""Result figures (fig05-fig10). Every number is read from results/ at run time.

    uv run --no-project src/figures.py nulls partners hours context routine motifs

"headline" is the main run; "capped" is results/robustness/ (no contacts from
crowded cells). "Usual" is all stay time of the people who have at least one
partner of the class. Shares of time are person-weighted person half hours.
"""

from __future__ import annotations

import csv
import json
from collections import defaultdict

import numpy as np
from matplotlib.patches import Circle, FancyArrowPatch, Rectangle

from figures import AXIS, CLASS_COLORS, GRID, INK, INK2, RESULTS, SURFACE, box, canvas, save, title

CAPPED = RESULTS / "robustness"
FRIEND = CLASS_COLORS["Friends"]
FRIEND_CAPPED = "#9dc8f7"
CAPPED_LINE = "#0e3d7e"
USUAL = "#9c9c9c"
P_COLORS = {0.01: "#84b9f3", 0.001: "#257de0", 0.0001: "#0e3d7e"}  # ordinal: looser to stricter
BASE = "baseline: users with Friends"


def table(name, folder=RESULTS):
    with open(folder / name) as handle:
        return list(csv.DictReader(handle))


def numbers(folder=RESULTS):
    return json.loads((folder / "numbers.json").read_text())


def pct(value, digits=0):
    return f"{100 * value:.{digits}f}%"


def axes(fig, x, y, w, h, *, grid="y"):
    """An axes placed in the 1280 x 720 coordinates of the canvas."""
    ax = fig.add_axes((x / 1280, y / 720, w / 1280, h / 720))
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(AXIS)
    ax.tick_params(length=0, labelsize=13)
    if grid:
        ax.grid(axis=grid, color=GRID, lw=1)
        ax.set_axisbelow(True)
    return ax


def percent_axis(axis, values):
    axis.set_ticks(values, [f"{v:g}%" for v in values])


def swatch(ax, x, y, color, label, *, line=None):
    if line:
        ax.plot([x, x + 30], [y, y], color=color, lw=3, ls=line)
    else:
        ax.add_patch(Rectangle((x, y - 8), 22, 16, facecolor=color, linewidth=0))
    ax.text(x + (38 if line else 30), y, label, fontsize=13, va="center")


def footnote(ax, text):
    ax.text(32, 12, text, fontsize=13, color=INK2, va="bottom", linespacing=1.45)


def cap_description():
    f = numbers(CAPPED)["filter"]
    return f["max_people_in_cell"], f["share_person_half_hours_removed"], f["share_pair_half_hours_removed"]


# ---- 5. observed against null ----------------------------------------------
def null_vs_observed():
    recast, capped = numbers()["recast"], numbers(CAPPED)["recast"]
    days_thr, overlap_thr = recast["persistence_threshold_days"], recast["overlap_threshold"]
    persistence = table("ccdf_persistence.csv")
    overlap = table("ccdf_overlap.csv")

    fig, ax = canvas()
    title(ax, "Real contacts against random ones", "Share of linked pairs above a value. Dashed line: the p_rnd = 0.001 threshold of RECAST.")
    swatch(ax, 880, 678, FRIEND, "observed", line="-")
    swatch(ax, 1050, 678, USUAL, "random graphs", line="-")

    left = axes(fig, 105, 150, 500, 400)
    right = axes(fig, 735, 150, 500, 400)
    for key, color, column in (("observed", FRIEND, "observed_ccdf"), ("null", USUAL, "null_ccdf")):
        x = [0] + [int(r["meeting_days_high"]) for r in persistence]
        y = [100.0] + [100 * float(r[column]) for r in persistence]
        keep = [(a, b) for a, b in zip(x, y) if b > 0]
        left.step(*zip(*keep), where="post", color=color, lw=2.5)
        pts = [(float(r["overlap"]), 100 * float(r[column])) for r in overlap if r[column] and float(r[column]) > 0]
        right.plot(*zip(*pts), color=color, lw=2.5)
    for panel, threshold, top in ((left, days_thr, 66), (right, overlap_thr, 0.6)):
        panel.set_yscale("log")
        panel.set_ylim(1e-4, 150)
        panel.set_yticks([100, 10, 1, 0.1, 0.01, 0.001, 0.0001], ["100%", "10%", "1%", "0.1%", "0.01%", "0.001%", "0.0001%"])
        panel.minorticks_off()
        panel.tick_params(axis="x", pad=9)
        panel.set_xlim(0, top)
        panel.axvline(threshold, color=INK, lw=1.5, ls=(0, (4, 3)))
        panel.axhline(0.1, color=INK2, lw=1, ls=(0, (1, 3)))
    left.text(days_thr + 1.2, 40, f"threshold: more\nthan {days_thr} days", fontsize=13, va="center")
    right.text(overlap_thr + 0.012, 40, f"threshold: overlap\nabove {overlap_thr:.3f}", fontsize=13, va="center")
    left.set_xlabel("days on which the pair met (of 74)", fontsize=15)
    right.set_xlabel("topological overlap of the pair", fontsize=15)
    ax.text(32, 582, "Regularity: pairs meeting on more than x days", fontsize=16, fontweight="bold")
    ax.text(662, 582, "Overlap: pairs with overlap above x", fontsize=16, fontweight="bold")

    max_cell, _, _ = cap_description()
    footnote(
        ax,
        "The random graphs keep each person's daily number of contacts on average, but know nothing about geography, so part of the\n"
        f"gap can come from where people live and move. Without cells holding more than {max_cell} people the thresholds change to "
        f"more than {capped['persistence_threshold_days']} days\nand overlap above {capped['overlap_threshold']:.3f}. "
        "Dotted line: 0.1% of pairs.",
    )
    save(fig, "fig05_null_vs_observed")


# ---- 6. friends per person --------------------------------------------------
BANDS = ["0", "1-4", "5-19", "20-99", "100-499", "500+"]


def friend_rows(folder):
    rows = {float(r["p_rnd"]): r for r in table("recast_sensitivity.csv", folder) if r["class"] == "Friends"}
    return {p: ([100 * float(rows[p][f"share_users_{b}"]) for b in BANDS], float(rows[p]["median"])) for p in rows}


def friends_per_person():
    head, capped = friend_rows(RESULTS), friend_rows(CAPPED)
    max_cell, person_removed, pair_removed = cap_description()
    medians = [head[p][1] for p in (0.01, 0.001, 0.0001)] + [capped[0.001][1]]

    fig, ax = canvas()
    title(
        ax,
        "How many friends? It depends on the settings",
        f"Share of 100,000 people by number of RECAST friends. Median: from {min(medians):g} to {max(medians):g} across the runs below.",
    )
    x = np.arange(len(BANDS))

    def bars(panel, series, width):
        for i, (values, color, labelled) in enumerate(series):
            offset = (i - (len(series) - 1) / 2) * width
            panel.bar(x + offset, values, width * 0.9, color=color, linewidth=0)
            if labelled:
                for xi, v in zip(x, values):
                    text = "0" if v == 0 else "<1" if v < 1 else f"{v:.0f}"
                    panel.text(xi + offset, v + 0.8, text, fontsize=13, ha="center", va="bottom")
        panel.set_xticks(x, ["none", "1-4", "5-19", "20-99", "100-499", "500+"])
        panel.set_ylim(0, 52)
        percent_axis(panel.yaxis, [0, 10, 20, 30, 40, 50])
        panel.set_xlabel("number of friends", fontsize=14)

    ax.text(32, 586, "1. Change the parameter p_rnd", fontsize=17, fontweight="bold")
    ax.text(672, 586, "2. Remove crowded cells (p_rnd = 0.001)", fontsize=17, fontweight="bold")
    left = axes(fig, 80, 232, 540, 300)
    right = axes(fig, 720, 232, 530, 300)
    bars(left, [(head[0.01][0], P_COLORS[0.01], False), (head[0.001][0], P_COLORS[0.001], True), (head[0.0001][0], P_COLORS[0.0001], False)], 0.29)
    bars(right, [(head[0.001][0], FRIEND, True), (capped[0.001][0], FRIEND_CAPPED, True)], 0.42)
    for px, p, label in ((80, 0.01, "p_rnd 0.01"), (250, 0.001, "0.001 (main, labelled)"), (500, 0.0001, "0.0001")):
        swatch(ax, px, 556, P_COLORS[p], label)
    swatch(ax, 720, 556, FRIEND, "all contacts")
    swatch(ax, 900, 556, FRIEND_CAPPED, f"no cells above {max_cell} people")

    def tile(px, w, color, head_text, data):
        values, median = data
        box(ax, px, 70, w, 108, edge=color, lw=2.5)
        ax.text(px + 12, 155, head_text, fontsize=13, color=INK2, va="center")
        ax.text(px + 12, 122, f"median {median:g}", fontsize=21, fontweight="bold", va="center")
        ax.text(px + 12, 90, f"{values[0]:.0f}% have none", fontsize=15, va="center")

    for i, (p, name) in enumerate(((0.01, "p_rnd 0.01"), (0.001, "p_rnd 0.001"), (0.0001, "p_rnd 0.0001"))):
        tile(32 + i * 198, 186, P_COLORS[p], name, head[p])
    tile(672, 280, FRIEND, "all contacts", head[0.001])
    tile(968, 280, FRIEND_CAPPED, "crowded cells removed", capped[0.001])
    footnote(
        ax,
        f"The cap drops {pct(person_removed)} of stay time but {pct(pair_removed)} of pair half hours, then reruns RECAST with new thresholds.\n"
        "Counts also grow with the number of people in the sample. These are labels from co-presence, not surveyed friendships.",
    )
    save(fig, "fig06_friends_per_person")


# ---- shared time tallies -----------------------------------------------------
def routine_tally(folder):
    """{(class, key): person half hours} from meetings_by_routine.csv."""
    tally = defaultdict(float)
    for r in table("meetings_by_routine.csv", folder):
        v, name = float(r["person_half_hours"]), r["class"]
        tally[name, "all"] += v
        tally[name, r["routine"]] += v
        tally[name, "day", r["working_day"], int(r["t"]) // 2] += v
        tally[name, "day", r["working_day"]] += v
        if r["work_observed"] == "false":
            tally[name, "no_work_day"] += v
        if r["working_day"] == "false":
            tally[name, "non_working"] += v
    return tally


def share(tally, name, key):
    return tally[name, key] / tally[name, "all"]


# ---- 7. hours ----------------------------------------------------------------
def meetings_by_hour():
    head, capped = routine_tally(RESULTS), routine_tally(CAPPED)

    def curve(tally, name, day):
        return np.array([100 * tally[name, "day", day, h] / tally[name, "day", day] for h in range(24)])

    gap = max(np.abs(curve(head, BASE, d) - curve(capped, BASE, d)).max() for d in ("true", "false"))
    fig, ax = canvas()
    title(ax, "When are friends in the same place?", "How each kind of day's time spreads over the hours: time with a friend there, against usual stay time")
    swatch(ax, 32, 592, FRIEND, "with a friend", line="-")
    swatch(ax, 220, 592, CAPPED_LINE, "with a friend, crowded cells removed", line=(0, (3, 2)))
    swatch(ax, 580, 592, USUAL, "usual: all stay time of people with a friend", line="-")

    for i, (day, name) in enumerate((("true", "Working days"), ("false", "Other days"))):
        left = 80 + i * 625
        panel = axes(fig, left, 128, 550, 390)
        panel.plot(range(24), curve(head, BASE, day), color=USUAL, lw=3)
        panel.plot(range(24), curve(head, "Friends", day), color=FRIEND, lw=3)
        panel.plot(range(24), curve(capped, "Friends", day), color=CAPPED_LINE, lw=2, ls=(0, (3, 2)))
        panel.set_xlim(0, 23)
        panel.set_ylim(0, 8.5)
        percent_axis(panel.yaxis, [0, 2, 4, 6, 8])
        panel.set_xticks([0, 4, 8, 12, 16, 20, 23], ["00h", "04h", "08h", "12h", "16h", "20h", "23h"])
        panel.tick_params(axis="x", pad=9)
        ax.text(left - 48, 540, name, fontsize=17, fontweight="bold")

        hours, span = (range(8, 17), "08h-17h") if day == "true" else (range(11, 17), "11h-17h")
        friend, usual, without = (
            sum(curve(t, n, day)[h] for h in hours) for t, n in ((head, "Friends"), (head, BASE), (capped, "Friends"))
        )
        panel.text(
            12, 0.5, f"{span}, share of the day's time\nwith a friend {friend:.0f}%, usual {usual:.0f}%\ncrowded cells removed {without:.0f}%",
            fontsize=14, ha="center", va="bottom", bbox={"facecolor": SURFACE, "edgecolor": AXIS, "boxstyle": "round,pad=0.45"},
        )
    footnote(
        ax,
        "Each curve adds to 100% over the day. Working days are detected from the data, not from a calendar. Same cell is a proxy for meeting.\n"
        f"The usual curve of the capped run (not drawn) differs from the grey one by at most {gap:.1f} points in any hour.",
    )
    save(fig, "fig07_meetings_by_hour")


# ---- 8. context --------------------------------------------------------------
CONTEXTS = ["home-home", "work-work", "home-work", "home-other", "work-other", "other-other"]


def context_shares(folder, name="Friends"):
    tally = defaultdict(float)
    for r in table("meetings_by_hour_context.csv", folder):
        if r["class"] == name:
            tally[r["context"]] += float(r["person_half_hours"])
    total = sum(tally.values())
    return [100 * tally[c] / total for c in CONTEXTS]


def meetings_by_context():
    head, capped = routine_tally(RESULTS), routine_tally(CAPPED)

    def places(tally, name):
        home, work = share(tally, name, "at_home"), share(tally, name, "at_work")
        return [100 * home, 100 * work, 100 * (1 - home - work)]

    series = [
        ("with a friend", FRIEND, places(head, "Friends")),
        ("with a friend, crowded cells removed", FRIEND_CAPPED, places(capped, "Friends")),
        ("usual (all contacts run)", USUAL, places(head, BASE)),
    ]
    usual_capped = places(capped, BASE)

    fig, ax = canvas()
    title(ax, "Where is a person when a friend is there?", "Home and work are guesses from each person's own pings; work = most frequent weekday daytime cell")
    ax.text(32, 590, "The person's own place, against their usual time", fontsize=17, fontweight="bold")
    for (label, color, _), px, py in zip(series, (32, 215, 32), (556, 556, 528)):
        swatch(ax, px, py, color, label)

    panel = axes(fig, 70, 140, 680, 360)
    x = np.arange(3)
    width = 0.27
    for i, (_, color, values) in enumerate(series):
        offset = (i - 1) * width
        panel.bar(x + offset, values, width * 0.92, color=color, linewidth=0)
        for xi, v in zip(x, values):
            panel.text(xi + offset, v + 0.8, f"{v:.0f}%", fontsize=15, ha="center", va="bottom")
    panel.set_xticks(x, ["at home", "at the work cell", "anywhere else"])
    panel.tick_params(axis="x", labelsize=15)
    panel.set_ylim(0, 56)
    percent_axis(panel.yaxis, [0, 10, 20, 30, 40, 50])

    ax.text(805, 590, "Both sides of a friend pair", fontsize=17, fontweight="bold")
    ax.text(805, 562, "no usual value exists for pairs", fontsize=13, color=INK2)
    both, both_capped = context_shares(RESULTS), context_shares(CAPPED)
    side = axes(fig, 945, 140, 285, 390, grid=None)
    y = np.arange(len(CONTEXTS))[::-1]
    side.barh(y + 0.19, both, 0.36, color=FRIEND, linewidth=0)
    side.barh(y - 0.19, both_capped, 0.36, color=FRIEND_CAPPED, linewidth=0)
    for yi, a, b in zip(y, both, both_capped):
        side.text(a + 0.6, yi + 0.19, f"{a:.0f}%", fontsize=13, va="center")
        side.text(b + 0.6, yi - 0.19, f"{b:.0f}%", fontsize=13, va="center")
    side.set_yticks(y, [c.replace("-", " + ") for c in CONTEXTS])
    side.set_xlim(0, 36)
    side.set_xticks([])
    side.spines["bottom"].set_visible(False)

    other_work = 100 * share(head, "Acquaintances", "at_work"), 100 * share(head, "baseline: users with Acquaintances", "at_work")
    footnote(
        ax,
        f"Usual time in the capped run: {usual_capped[0]:.0f}% home, {usual_capped[1]:.0f}% work, {usual_capped[2]:.0f}% elsewhere. "
        "Home against usual depends on the run: do not read it as a result.\n"
        f"The work share is not special to friends: pairs labelled acquaintances show {other_work[0]:.0f}% at work against {other_work[1]:.0f}% usual. "
        "Shares are person-weighted.",
    )
    save(fig, "fig08_meetings_by_context")


# ---- 9. routine --------------------------------------------------------------
ROUTINE = [
    ("at_work", "at the work cell"),
    ("at_home", "at home"),
    ("elsewhere_before_work", "elsewhere, before work"),
    ("elsewhere_between_work", "elsewhere, between work stays"),
    ("elsewhere_after_work_before_home", "elsewhere, after work, before home"),
    ("elsewhere_after_returning_home", "elsewhere, after going home"),
    ("elsewhere_no_work_that_day", "elsewhere, day with no work stay"),
]


def meetings_in_routine():
    head, capped = routine_tally(RESULTS), routine_tally(CAPPED)
    fig, ax = canvas()
    title(ax, "Where in the daily routine?", "Share of the time with a friend there, against the usual stay time of people with a friend")
    swatch(ax, 32, 592, FRIEND, "with a friend")
    swatch(ax, 200, 592, FRIEND_CAPPED, "crowded cells removed")
    swatch(ax, 430, 592, USUAL, "usual")

    panel = axes(fig, 345, 80, 470, 480, grid="x")
    y = np.arange(len(ROUTINE))[::-1]
    for offset, tally, name, color in ((0.27, head, "Friends", FRIEND), (0, capped, "Friends", FRIEND_CAPPED), (-0.27, head, BASE, USUAL)):
        values = [100 * share(tally, name, key) for key, _ in ROUTINE]
        panel.barh(y + offset, values, 0.25, color=color, linewidth=0)
        for yi, v in zip(y, values):
            panel.text(v + 0.5, yi + offset, f"{v:.0f}%" if v >= 1 else "<1%", fontsize=13, va="center")
    panel.set_yticks(y, [label for _, label in ROUTINE])
    panel.tick_params(axis="y", labelsize=15)
    panel.set_xlim(0, 52)
    percent_axis(panel.xaxis, [0, 10, 20, 30, 40, 50])

    ax.text(865, 590, "Which days?", fontsize=17, fontweight="bold")

    def tile(bottom, heading, key):
        box(ax, 865, bottom, 383, 190)
        ax.text(883, bottom + 160, heading, fontsize=15, fontweight="bold", va="center")
        for i, (label, tally, name, color) in enumerate(
            (("with a friend", head, "Friends", FRIEND), ("crowded cells removed", capped, "Friends", FRIEND_CAPPED), ("usual", head, BASE, USUAL))
        ):
            yy = bottom + 118 - 44 * i
            ax.add_patch(Rectangle((883, yy - 10), 14, 20, facecolor=color, linewidth=0))
            ax.text(908, yy, label, fontsize=15, va="center")
            ax.text(1228, yy, pct(share(tally, name, key)), fontsize=24, fontweight="bold", va="center", ha="right")

    tile(350, "On days with no stay at the work cell", "no_work_day")
    tile(130, "On non-working days", "non_working")
    ax.text(
        865, 108, "A meeting at the work cell can only fall on\na day with a work stay, so the upper box\npartly repeats the work bar.",
        fontsize=13, color=INK2, va="top", linespacing=1.45,
    )
    footnote(ax, "Categories come from each person's own stays; unseen time is not counted. Capped usual values are close to the grey ones.")
    save(fig, "fig09_meetings_in_routine")


# ---- 10. social motifs -------------------------------------------------------
HOUR_BANDS = [("night_00_06", "0-6h"), ("morning_06_11", "6-11h"), ("midday_11_17", "11-17h"), ("evening_17_24", "17-24h")]


def social_motifs():
    examples = table("motif_examples.csv")[:6]
    capped = {(r["edges"], r["node_roles"], r["node_ties"]): r for r in table("motif_social_patterns.csv", CAPPED)}
    timing = table("motif_social_timing.csv")
    motif_numbers, capped_numbers = numbers()["motifs"], numbers(CAPPED)["motifs"]

    fig, ax = canvas()
    title(ax, "A day's places, and where a friend was there", "The six most frequent daily patterns that include a friend. Share of person-days that have a pattern.")
    # legend
    for px, face, label in ((32, FRIEND, "a friend was also staying there that day"), (400, SURFACE, "no friend, bridge or acquaintance there")):
        ax.add_patch(Circle((px + 10, 596), 10, facecolor=face, edgecolor=INK, linewidth=1.6))
        ax.text(px + 28, 596, label, fontsize=13, va="center")
    ax.text(760, 596, "H home   W work cell   O other     arrows: moves", fontsize=13, va="center")

    w, h = 396, 238
    for index, row in enumerate(examples):
        x0, y0 = 32 + (index % 3) * (w + 14), 330 - (index // 3) * (h + 12)
        box(ax, x0, y0, w, h)
        roles, ties = row["node_roles"].split("|"), row["node_ties"].split("|")
        share_here = float(row["share_of_user_days_with_a_motif"])
        other = capped.get((row["edges"], row["node_roles"], row["node_ties"]))
        ax.text(x0 + 16, y0 + h - 28, pct(share_here, 1), fontsize=24, fontweight="bold", va="center")
        if other:
            ax.text(
                x0 + w - 14, y0 + h - 28, f"capped run: {pct(float(other['share_of_user_days_with_a_motif']), 1)}",
                fontsize=13, color=INK2, ha="right", va="center",
            )
        n = len(roles)
        centre_y = y0 + 142
        spots = {1: [(0.5, 0)], 2: [(0.3, 0), (0.7, 0)], 3: [(0.2, -14), (0.5, 24), (0.8, -14)]}[n]
        xy = [(x0 + w * fx, centre_y + dy) for fx, dy in spots]
        edges = [tuple(map(int, e.split(">"))) for e in row["edges"].split(";") if e]
        # in the three-place loop the arrows bow outwards, away from the third node
        bend, shrink = (0.22, 36) if n < 3 else (-0.2, 28)
        for a, b in edges:
            ax.add_patch(
                FancyArrowPatch(xy[a], xy[b], connectionstyle=f"arc3,rad={bend}", arrowstyle="-|>", mutation_scale=15,
                                linewidth=1.7, color=INK2, shrinkA=shrink, shrinkB=shrink, zorder=2)  # fmt: skip
            )
        for (cx, cy), role, tie in zip(xy, roles, ties):
            friend = tie == "friend"
            assert tie in ("friend", "none")
            ax.add_patch(Circle((cx, cy), 25, facecolor=FRIEND if friend else SURFACE, edgecolor=INK, linewidth=1.8, zorder=3))
            ax.text(cx, cy, {"home": "H", "work": "W", "other": "O"}[role], fontsize=17, fontweight="bold",
                    color=SURFACE if friend else INK, ha="center", va="center", zorder=4)  # fmt: skip

        # when was the friend there: share of this pattern's days, per friend node
        friend_nodes = [i for i, tie in enumerate(ties) if tie == "friend"]
        ax.text(x0 + 16, y0 + 83, "friend there during", fontsize=13, color=INK2, va="center")
        for k, (_, label) in enumerate(HOUR_BANDS):
            ax.text(x0 + 136 + 68 * k, y0 + 62, label, fontsize=13, color=INK2, ha="center", va="center")
        for line, node in enumerate(friend_nodes):
            yy = y0 + 36 - 24 * line
            ax.text(x0 + 16, yy, {"home": "at H", "work": "at W", "other": "at O"}[roles[node]], fontsize=13, va="center")
            for k, (band, _) in enumerate(HOUR_BANDS):
                found = [
                    int(r["user_days"]) for r in timing
                    if r["pattern_id"] == row["pattern_id"] and int(r["canonical_node"]) == node and r["tie"] == "friend" and r["hour_band"] == band
                ]
                # rows are split by routine; adding several would count a day twice
                assert len(found) <= 1
                days = sum(found)
                ax.text(x0 + 136 + 68 * k, yy, pct(days / int(row["user_days"])), fontsize=14, ha="center", va="center")

    footnote(
        ax,
        f"A friend was there on {pct(motif_numbers['share_of_user_days_with_a_motif_meeting_a_friend'])} of person-days with a pattern "
        f"({pct(capped_numbers['share_of_user_days_with_a_motif_meeting_a_friend'])} capped). Node colour: at some time that day, not\n"
        "necessarily on arrival. Home is always drawn, even without a stay there. Hour columns have unequal widths and can add to over 100%.",
    )
    save(fig, "fig10_social_motifs")


RESULT_FIGURES = {
    "nulls": null_vs_observed,
    "partners": friends_per_person,
    "hours": meetings_by_hour,
    "context": meetings_by_context,
    "routine": meetings_in_routine,
    "motifs": social_motifs,
}
