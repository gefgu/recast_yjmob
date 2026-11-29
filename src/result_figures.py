"""Result figures (fig05-fig10). Every number is read from results/ at run time.

    uv run --no-project src/figures.py nulls partners hours context routine motifs

"All contacts" is the main run; "crowds removed" is results/robustness/ (no
contacts from crowded cells). "Everyone's usual" is all stay time of the people
who have at least one partner of the class; "same people's usual" is matched
(results/matched_baseline.csv, src/matched_baseline.py). Shares of time are
person-weighted person half hours.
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
REMOVED = "#c2418a"  # "crowds removed", the same colour in every figure
USUAL = "#8a8a8a"  # usual time (matched where it says "same people")
USUAL_LIGHT = "#cfcfcf"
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


def circular():
    days = numbers()["recast"]["persistence_threshold_days"]
    return f"Friends must meet on more than {days} days, which favours places people return to."


def matched():
    """{(run, class, measure): (with partner, everyone's usual, same people's usual)}"""
    return {
        (r["run"], r["class"], r["measure"]): tuple(100 * float(r[k]) for k in ("with_partner", "pooled_usual", "matched_usual"))
        for r in table("matched_baseline.csv")
    }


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
    title(ax, "Real contacts against random ones", "Share of linked pairs above a value. Dashed: threshold, passed by at most 1 in 1,000 random pairs.")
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

    footnote(
        ax,
        "Random graphs ignore geography, so part of the gap is where people live and move.\n"
        f"Crowds removed: thresholds are more than {capped['persistence_threshold_days']} days and overlap above {capped['overlap_threshold']:.3f}.",
    )
    save(fig, "fig05_null_vs_observed")


# ---- 6. friends per person --------------------------------------------------
BANDS = ["0", "1-4", "5-19", "20-99", "100-499", "500+"]


def friend_rows(folder):
    rows = {float(r["p_rnd"]): r for r in table("recast_sensitivity.csv", folder) if r["class"] == "Friends"}
    return {p: ([100 * float(rows[p][f"share_users_{b}"]) for b in BANDS], float(rows[p]["median"])) for p in rows}


def friends_per_person():
    head, capped = friend_rows(RESULTS), friend_rows(CAPPED)
    max_cell, _, _ = cap_description()
    grid = [rows[p][1] for rows in (head, capped) for p in rows]
    changes = {(r["all_contacts"], r["crowds_removed"]): int(r["pairs"]) for r in table("crowd_label_changes.csv")}
    kept = changes["Friends", "Friends"] / sum(v for (before, _), v in changes.items() if before == "Friends")

    fig, ax = canvas()
    title(
        ax,
        "How many friends? It depends on the settings",
        f"Share of 100,000 people by number of RECAST friends. Median anywhere from {min(grid):g} to {max(grid):g}.",
    )
    x = np.arange(len(BANDS))

    def bars(panel, series, width):
        for i, (values, color, labelled) in enumerate(series):
            offset = (i - (len(series) - 1) / 2) * width
            panel.bar(x + offset, values, width * 0.9, color=color, linewidth=0)
            if labelled:
                for xi, v in zip(x, values):
                    text = "0" if v == 0 else "<1" if v < 1 else f"{v:.0f}"
                    panel.text(xi + offset, v + 0.8, text, fontsize=14, ha="center", va="bottom")
        panel.set_xticks(x, ["none", "1-4", "5-19", "20-99", "100-499", "500+"])
        panel.set_ylim(0, 52)
        percent_axis(panel.yaxis, [0, 10, 20, 30, 40, 50])
        panel.set_xlabel("number of friends", fontsize=14)

    ax.text(32, 586, "1. Change the parameter p_rnd", fontsize=17, fontweight="bold")
    ax.text(672, 586, "2. Remove crowded cells (p_rnd = 0.001)", fontsize=17, fontweight="bold")
    left = axes(fig, 80, 242, 540, 290)
    right = axes(fig, 720, 242, 530, 290)
    bars(left, [(head[0.01][0], P_COLORS[0.01], False), (head[0.001][0], P_COLORS[0.001], True), (head[0.0001][0], P_COLORS[0.0001], False)], 0.29)
    bars(right, [(head[0.001][0], FRIEND, True), (capped[0.001][0], REMOVED, True)], 0.42)
    for px, p, label in ((80, 0.01, "p_rnd 0.01"), (250, 0.001, "0.001 (main, labelled)"), (500, 0.0001, "0.0001")):
        swatch(ax, px, 556, P_COLORS[p], label)
    swatch(ax, 720, 556, FRIEND, "all contacts")
    swatch(ax, 900, 556, REMOVED, f"crowds removed (cells above {max_cell})")

    # median friends over the whole grid of settings
    box(ax, 32, 72, 1216, 116)
    ax.text(52, 164, "Median friends", fontsize=15, fontweight="bold", va="center")
    for i, p in enumerate((0.01, 0.001, 0.0001)):
        ax.text(470 + 290 * i, 164, f"p_rnd {p:g}", fontsize=15, color=INK2, ha="center", va="center")
    for line, (label, rows, color) in enumerate((("all contacts", head, FRIEND), ("crowds removed", capped, REMOVED))):
        yy = 130 - 36 * line
        ax.add_patch(Rectangle((52, yy - 8), 22, 16, facecolor=color, linewidth=0))
        ax.text(84, yy, label, fontsize=15, va="center")
        for i, p in enumerate((0.01, 0.001, 0.0001)):
            values, median = rows[p]
            ax.text(470 + 290 * i, yy, f"{median:g}", fontsize=22, fontweight="bold", ha="right", va="center")
            ax.text(482 + 290 * i, yy, f"({values[0]:.0f}% none)", fontsize=14, color=INK2, va="center")
    footnote(
        ax,
        f"Not the same pairs either: {pct(kept)} of friend pairs are still friends with crowds removed (p_rnd 0.001).\n"
        "Counts also grow with sample size. Labels from co-presence, not surveyed friendships.",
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

    fig, ax = canvas()
    title(ax, "When are friends in the same place?", "How each kind of day's time spreads over the hours: time with a friend there, against usual stay time")
    swatch(ax, 32, 592, FRIEND, "with a friend", line="-")
    swatch(ax, 220, 592, REMOVED, "with a friend, crowds removed", line=(0, (3, 2)))
    swatch(ax, 520, 592, USUAL, "everyone's usual (all stay time of people with a friend)", line="-")

    for i, (day, name) in enumerate((("true", "Working days"), ("false", "Other days"))):
        left = 80 + i * 625
        panel = axes(fig, left, 128, 550, 390)
        panel.plot(range(24), curve(head, BASE, day), color=USUAL, lw=3)
        panel.plot(range(24), curve(head, "Friends", day), color=FRIEND, lw=3)
        panel.plot(range(24), curve(capped, "Friends", day), color=REMOVED, lw=2.5, ls=(0, (3, 2)))
        panel.set_xlim(0, 23)
        panel.set_ylim(0, 8.5)
        percent_axis(panel.yaxis, [0, 2, 4, 6, 8])
        panel.set_xticks([0, 4, 8, 12, 16, 20, 23], ["00h", "04h", "08h", "12h", "16h", "20h", "23h"])
        panel.tick_params(axis="x", pad=9)
        ax.text(left - 48, 540, name, fontsize=17, fontweight="bold")

        hours, span = (range(8, 17), "08h-17h") if day == "true" else (range(11, 17), "11h-17h")
        friend, usual, without, usual_without = (
            sum(curve(t, n, day)[h] for h in hours) for t, n in ((head, "Friends"), (head, BASE), (capped, "Friends"), (capped, BASE))
        )
        panel.text(
            12, 0.5,
            f"{span}, share of the day's time\nwith a friend {friend:.0f}%, usual {usual:.0f}%\n"
            f"crowds removed {without:.0f}%, usual {usual_without:.0f}%",
            fontsize=14, ha="center", va="bottom", bbox={"facecolor": SURFACE, "edgecolor": AXIS, "boxstyle": "round,pad=0.45"},
        )
    footnote(
        ax,
        f"{circular()} Same cell is a proxy for meeting.\n"
        "Each curve adds to 100%. Stays are cut at midnight, which pulls down the first and last hours.",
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
    values = matched()
    runs = (("all contacts", FRIEND, USUAL), ("crowds removed", REMOVED, USUAL_LIGHT))

    fig, ax = canvas()
    title(ax, "Where is a person when a friend is there?", "Against the same people's usual share, in the same half hour of the day and type of day")
    ax.text(32, 590, "The person's own place", fontsize=17, fontweight="bold")
    for px, py, color, label in (
        (32, 556, FRIEND, "with a friend"), (230, 556, USUAL, "same people's usual"),
        (32, 526, REMOVED, "with a friend, crowds removed"), (330, 526, USUAL_LIGHT, "their usual, crowds removed"),
    ):
        swatch(ax, px, py, color, label)

    panel = axes(fig, 70, 130, 680, 370)
    x = np.arange(3)
    width = 0.205
    places = ("at_home", "at_work", "neither_home_nor_work")
    for r, (run, friend_color, usual_color) in enumerate(runs):
        for k, (index, color) in enumerate(((0, friend_color), (2, usual_color))):
            offset = (2 * r + k - 1.5) * width + (r - 0.5) * 0.05
            heights = [values[run, "Friends", place][index] for place in places]
            panel.bar(x + offset, heights, width * 0.94, color=color, linewidth=0)
            for xi, v in zip(x, heights):
                panel.text(xi + offset, v + 0.8, f"{v:.0f}", fontsize=15, ha="center", va="bottom", fontweight="bold" if k == 0 else "normal")
    panel.set_xticks(x, ["at home", "at the work cell", "neither home nor work"])
    panel.tick_params(axis="x", labelsize=15)
    panel.set_ylim(0, 54)
    percent_axis(panel.yaxis, [0, 10, 20, 30, 40, 50])

    ax.text(805, 590, "Both sides of a friend pair", fontsize=17, fontweight="bold")
    ax.text(805, 562, "no usual value exists for pairs", fontsize=13, color=INK2)
    both, both_removed = context_shares(RESULTS), context_shares(CAPPED)
    side = axes(fig, 945, 130, 285, 400, grid=None)
    y = np.arange(len(CONTEXTS))[::-1]
    side.barh(y + 0.19, both, 0.36, color=FRIEND, linewidth=0)
    side.barh(y - 0.19, both_removed, 0.36, color=REMOVED, linewidth=0)
    for yi, a, b in zip(y, both, both_removed):
        side.text(a + 0.6, yi + 0.19, f"{a:.0f}%", fontsize=13, va="center")
        side.text(b + 0.6, yi - 0.19, f"{b:.0f}%", fontsize=13, va="center")
    side.set_yticks(y, [c.replace("-", " + ") for c in CONTEXTS])
    side.set_xlim(0, 36)
    side.set_xticks([])
    side.spines["bottom"].set_visible(False)

    a, b = values["all contacts", "Acquaintances", "at_work"], values["crowds removed", "Acquaintances", "at_work"]
    footnote(
        ax,
        f"{circular()} Home and work are guesses from pings.\n"
        f"Acquaintances at work: {a[0]:.0f}% against {a[2]:.0f}%; crowds removed {b[0]:.0f}% against {b[2]:.0f}%.",
    )
    save(fig, "fig08_meetings_by_context")


# ---- 9. routine --------------------------------------------------------------
ROUTINE = [
    ("at_work", "at the work cell"),
    ("at_home", "at home"),
    ("neither", "neither home nor work (sum of below)"),
    ("elsewhere_before_work", "before work"),
    ("elsewhere_between_work", "between work stays"),
    ("elsewhere_after_work_before_home", "after work, before home"),
    ("elsewhere_after_returning_home", "after going home"),
    ("elsewhere_no_work_that_day", "on a day with no work stay"),
]


def meetings_in_routine():
    head, capped = routine_tally(RESULTS), routine_tally(CAPPED)
    values = matched()
    fig, ax = canvas()
    title(ax, "Where in the daily routine?", "Share of the time with a friend there, by what the person's day looked like at that moment")
    swatch(ax, 32, 592, FRIEND, "with a friend")
    swatch(ax, 190, 592, REMOVED, "crowds removed")
    swatch(ax, 370, 592, USUAL, "everyone's usual")

    def value(tally, name, key):
        if key == "neither":
            return 100 * (1 - share(tally, name, "at_work") - share(tally, name, "at_home"))
        return 100 * share(tally, name, key)

    panel = axes(fig, 340, 66, 380, 504, grid="x")
    y = np.array([8.3, 7.3, 6.0, 4.9, 3.9, 2.9, 1.9, 0.9])
    for offset, tally, name, color in ((0.27, head, "Friends", FRIEND), (0, capped, "Friends", REMOVED), (-0.27, head, BASE, USUAL)):
        heights = [value(tally, name, key) for key, _ in ROUTINE]
        panel.barh(y + offset, heights, 0.25, color=color, linewidth=0)
        for yi, v in zip(y, heights):
            panel.text(v + 0.6, yi + offset, f"{v:.0f}%" if v >= 1 else "<1%", fontsize=13, va="center")
    panel.set_yticks(y, [label for _, label in ROUTINE])
    panel.tick_params(axis="y", labelsize=14)
    panel.set_xlim(0, 56)
    panel.set_ylim(0.4, 8.8)
    percent_axis(panel.xaxis, [0, 10, 20, 30, 40, 50])

    ax.text(780, 592, "Same people, compared with themselves", fontsize=16, fontweight="bold", va="center")

    def block(bottom, heading, measure):
        box(ax, 780, bottom, 468, 150)
        ax.text(796, bottom + 126, heading, fontsize=15, fontweight="bold", va="center")
        for px, text in ((1040, "with\nfriend"), (1128, "same\npeople"), (1212, "every-\none")):
            ax.text(px, bottom + 92, text, fontsize=13, color=INK2, ha="center", va="center", linespacing=1.1)
        for line, (run, label, color) in enumerate((("all contacts", "all contacts", FRIEND), ("crowds removed", "crowds removed", REMOVED))):
            yy = bottom + 52 - 32 * line
            friend, everyone, same = values[run, "Friends", measure]
            ax.add_patch(Rectangle((796, yy - 8), 14, 16, facecolor=color, linewidth=0))
            ax.text(818, yy, label, fontsize=14, va="center")
            ax.text(1040, yy, f"{friend:.0f}%", fontsize=19, fontweight="bold", ha="center", va="center")
            ax.text(1128, yy, f"{same:.0f}%", fontsize=19, ha="center", va="center")
            ax.text(1212, yy, f"{everyone:.0f}%", fontsize=15, color=INK2, ha="center", va="center")

    block(418, "Neither home nor work cell", "neither_home_nor_work")
    block(258, "On non-working days", "non_working_day")
    block(98, "On days with no work stay", "day_without_work_stay")
    ax.text(780, 86, "Last box partly repeats the work result.", fontsize=13, color=INK2, va="top")
    footnote(ax, circular())
    save(fig, "fig09_meetings_in_routine")


# ---- 10. social motifs -------------------------------------------------------
HOUR_BANDS = [("night_00_06", "0-6h"), ("morning_06_11", "6-11h"), ("midday_11_17", "11-17h"), ("evening_17_24", "17-24h")]


def social_motifs():
    examples = table("motif_examples.csv")[:4]
    capped = {(r["edges"], r["node_roles"], r["node_ties"]): r for r in table("motif_social_patterns.csv", CAPPED)}
    timing = table("motif_social_timing.csv")
    inferred = {(r["run"], r["node_roles"], r["node_ties"]): float(r["share_without_home_stay"]) for r in table("motif_inferred_home.csv")}
    motif_numbers, capped_numbers = numbers()["motifs"], numbers(CAPPED)["motifs"]

    fig, ax = canvas()
    title(ax, "A day's places, and where a friend was there", "Four most frequent daily patterns with a friend. Share of person-days that have a daily pattern.")
    # legend
    for px, face, dash, label in ((32, FRIEND, "-", "a friend stayed there that day"), (330, SURFACE, "-", "no partner there"),
                                  (520, SURFACE, (0, (2, 2)), "home assumed, mostly not observed")):  # fmt: skip
        ax.add_patch(Circle((px + 10, 596), 10, facecolor=face, edgecolor=INK, linewidth=1.6, linestyle=dash))
        ax.text(px + 28, 596, label, fontsize=13, va="center")
    ax.text(870, 596, "H home   W work cell   O other", fontsize=13, va="center")

    w, h = 601, 250
    for index, row in enumerate(examples):
        x0, y0 = 32 + (index % 2) * (w + 14), 322 - (index // 2) * (h + 10)
        box(ax, x0, y0, w, h)
        roles, ties = row["node_roles"].split("|"), row["node_ties"].split("|")
        key = (row["node_roles"], row["node_ties"])
        without, without_removed = inferred["all contacts", *key], inferred["crowds removed", *key]
        assumed = without > 0.5  # the home node is mostly fastmob's anchor, not an observation
        share_here = float(row["share_of_user_days_with_a_motif"])
        other = capped[row["edges"], row["node_roles"], row["node_ties"]]
        ax.text(x0 + 18, y0 + h - 32, pct(share_here, 1), fontsize=28, fontweight="bold", va="center")
        ax.text(x0 + 140, y0 + h - 32, f"crowds removed: {pct(float(other['share_of_user_days_with_a_motif']), 1)}",
                fontsize=14, color=REMOVED, va="center")  # fmt: skip

        n = len(roles)
        assert n <= 2
        xy = [(x0 + 122, y0 + 122)] if n == 1 else [(x0 + 52, y0 + 122), (x0 + 196, y0 + 122)]
        for a, b in [tuple(map(int, e.split(">"))) for e in row["edges"].split(";") if e]:
            ax.add_patch(
                FancyArrowPatch(xy[a], xy[b], connectionstyle="arc3,rad=0.3", arrowstyle="-|>", mutation_scale=15, linewidth=1.7,
                                color=INK2, linestyle=(0, (4, 2)) if assumed else "-", shrinkA=34, shrinkB=34, zorder=2)  # fmt: skip
            )
        for i, ((cx, cy), role, tie) in enumerate(zip(xy, roles, ties)):
            friend = tie == "friend"
            assert tie in ("friend", "none")
            ax.add_patch(Circle((cx, cy), 28, facecolor=FRIEND if friend else SURFACE, edgecolor=INK, linewidth=1.8, zorder=3,
                                linestyle=(0, (2, 2)) if assumed and i == 0 else "-"))  # fmt: skip
            ax.text(cx, cy, {"home": "H", "work": "W", "other": "O"}[role], fontsize=19, fontweight="bold",
                    color=SURFACE if friend else INK, ha="center", va="center", zorder=4)  # fmt: skip

        # when was the friend there: share of this pattern's days, per friend node
        ax.text(x0 + 258, y0 + 174, "friend there during", fontsize=14, color=INK2, va="center")
        for k, (_, label) in enumerate(HOUR_BANDS):
            ax.text(x0 + 345 + 70 * k, y0 + 144, label, fontsize=14, color=INK2, ha="center", va="center")
        for line, node in enumerate(i for i, tie in enumerate(ties) if tie == "friend"):
            yy = y0 + 108 - 34 * line
            ax.text(x0 + 258, yy, {"home": "at H", "work": "at W", "other": "at O"}[roles[node]], fontsize=15, va="center")
            for k, (band, _) in enumerate(HOUR_BANDS):
                found = [
                    int(r["user_days"]) for r in timing
                    if r["pattern_id"] == row["pattern_id"] and int(r["canonical_node"]) == node and r["tie"] == "friend" and r["hour_band"] == band
                ]
                # rows are split by routine; adding several would count a day twice
                assert len(found) <= 1
                ax.text(x0 + 345 + 70 * k, yy, pct(sum(found) / int(row["user_days"])), fontsize=18, ha="center", va="center")

        if assumed:
            note = f"No stay at home observed on {pct(without)} of these days\n(crowds removed: {pct(without_removed)})."
        else:
            assert without == 0
            note = "A stay at home was observed on all of these days."
        ax.text(x0 + 18, y0 + 36, note, fontsize=15, va="center", linespacing=1.4, fontweight="bold" if assumed else "normal")

    footnote(
        ax,
        f"A friend was there on {pct(motif_numbers['share_of_user_days_with_a_motif_meeting_a_friend'])} of person-days with a daily pattern "
        f"({pct(capped_numbers['share_of_user_days_with_a_motif_meeting_a_friend'])} crowds removed).\n"
        "Crowds removed puts the home-only pattern first. Hour columns differ in width and overlap.",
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
