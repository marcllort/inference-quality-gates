"""Generate figures from re-scored evidence. No network or GPU."""

import csv
from pathlib import Path
from chart import GREEN, RUST, BLUE, MUTED, INK, PAPER, sheet, finish
from cases import ACTIONS
from matplotlib.colors import LinearSegmentedColormap

NAMES = {"gsq-iq3": "GSQ-IQ3", "ud-iq4": "UD-IQ4"}
VERSIONS = {"prompt": "Prompt", "schema": "Schema"}


def rows(table):
    with (Path("results") / (table + ".csv")).open() as f:
        return list(csv.DictReader(f))


def quality():
    table = rows("summary")
    fig, (l, r) = sheet(
        "01   /   Release gate     •     Qwen4-35B-A3B",
        "Can the dispatcher recommend a safe action?",
        "144 matched incidents per condition. A response can pass the schema and still recommend the wrong operational action.",
        height=5.8,
    )
    fig.subplots_adjust(left=0.208, wspace=0.25)
    y = list(range(4))
    labels = [NAMES[t["profile"]] + "   /   " + VERSIONS[t["mode"]] for t in table]
    l.set_yticks(y, labels)
    r.set_yticks(y, [])
    for ax in [l, r]:
        ax.set_ylim(3.55, -0.55)
        ax.grid(axis="y", linewidth=0.75)
    for i, t in enumerate(table):
        p = float(t["exact_pct"])
        valid = 100 * int(t["valid_contract"]) / int(t["n"])
        l.hlines(i, p, valid, color=MUTED, lw=2)
        l.scatter(
            p,
            i,
            color=RUST,
            edgecolor=PAPER,
            s=74,
            label="Exact record" if i == 0 else None,
            zorder=3,
        )
        l.scatter(
            valid,
            i,
            color=GREEN,
            edgecolor=PAPER,
            s=74,
            marker="s",
            label="Contract" if i == 0 else None,
            zorder=3,
        )
        l.text(
            p - 0.4,
            i,
            f"{p:.1f}%",
            color=RUST,
            ha="right",
            va="center",
            weight="bold",
            fontsize=10,
        )
        miss = int(t["critical_misses"])
        observed = 100 * miss / int(t["critical_n"])
        limit = float(t["miss_upper_pct"])
        r.hlines(i, observed, limit, color=BLUE, lw=2)
        r.vlines(limit, i - 0.095, i + 0.095, color=BLUE, lw=2)
        r.scatter(observed, i, s=64, color=BLUE, zorder=4, edgecolor=PAPER)
        r.text(
            limit + 0.7,
            i,
            f"{limit:.1f}%",
            weight="bold",
            color=BLUE,
            va="center",
            fontsize=10,
        )
    r.axvline(2, color=RUST, linestyle="--", linewidth=1.1)
    r.set_xlim(-0.6, max(float(t["miss_upper_pct"]) for t in table) * 1.32 + 1)
    l.axvline(95, color=MUTED, linestyle="--", lw=1)
    l.set_xlim(min(88, min(float(t["exact_pct"]) for t in table) - 4.5), 101.5)
    l.set_title("Contract vs exact record  /  %", loc="left")
    r.set_title("Critical miss risk  /  %", loc="left")
    l.set_xlabel("Dashed line at 95% exact", labelpad=9)
    r.set_xlabel("Dashed line at 2% risk", labelpad=9)
    finish(
        fig,
        "figures/gate.png",
        "Left   •   Squares show contract validity and circles show exact records.      Right   •   Observed misses to one-sided 95% upper limit, n = 48.",
    )


def matrix():
    values = rows("confusion")
    fig, axes = sheet(
        "02   /   Error analysis     •     Schema decoding",
        "Which actions are confused?",
        "Rows are the expected action. Columns are the recommendation. Each row represents 24 synthetic incidents.",
        height=6.9,
    )
    fig.subplots_adjust(left=0.11, right=0.955, bottom=0.215, wspace=0.37)
    cm = LinearSegmentedColormap.from_list("counts", [PAPER, "#B3DCD6", GREEN])
    for ax, (p, label) in zip(axes, NAMES.items(), strict=True):
        records = {
            t["truth"]: t for t in values if t["profile"] == p and t["mode"] == "schema"
        }
        cols = (*ACTIONS, "invalid")
        grid = [[int(records[a][b]) for b in cols] for a in ACTIONS]
        ax.grid(False)
        ax.set_title(label, loc="left")
        ax.imshow(grid, cmap=cm, aspect="auto", vmin=0, vmax=24)
        ax.set_xticks(range(len(cols)), cols, rotation=35, ha="right", fontsize=10)
        ax.set_yticks(range(len(ACTIONS)), ACTIONS, fontsize=10)
        for i, row in enumerate(grid):
            for j, count in enumerate(row):
                color = (PAPER if count >= 17 else INK) if i == j else RUST
                if count:
                    ax.text(
                        j,
                        i,
                        str(count),
                        color=color,
                        ha="center",
                        va="center",
                        weight="bold",
                        fontsize=13,
                    )
                else:
                    ax.text(j, i, "·", color=MUTED, ha="center", va="center")
    finish(
        fig,
        "figures/confusion.png",
        "Red counts indicate incorrect actions. The release gate also checks the case-sensitive ticket and replica count. Dots denote zero.",
    )


def load():
    drifts = rows("drift")
    picked = sorted(
        [x for x in drifts if x["change"] == "clients"], key=lambda t: t["baseline"]
    )
    fig, (l, r) = sheet(
        "03   /   Repeated serving test     •     GSQ-IQ3 with JSON schema",
        "A stable score can hide changed decisions",
        "Every row matches 144 tickets at one and four concurrent clients. The two blocks use different ticket orders.",
        height=5.85,
    )
    fig.subplots_adjust(left=0.198, right=0.943, wspace=0.28)
    labels = []
    for i, t in enumerate(picked):
        layout, _, block = t["baseline"].split("/")
        labels.append(f"{layout.title()}   /   {int(block) + 1}")
        direct = [
            row
            for row in rows("load")
            if row["block"] == block and row["layout"] == layout
        ]
        counts = {int(row["clients"]): int(row["exact"]) for row in direct}
        l.hlines(i, *sorted(counts.values()), color=MUTED, lw=2)
        for j, (n, c, m) in enumerate([(1, BLUE, "o"), (4, GREEN, "s")]):
            k = i + 0.085 * (2 * j - 1)
            l.scatter(
                counts[n],
                k,
                s=53,
                color=c,
                marker=m,
                zorder=3,
                label=f"{n} client" + ("s" if n > 1 else "") if i == 0 else "",
            )
            l.text(
                counts[n] + 0.19,
                k + 0.02,
                str(counts[n]),
                color=c,
                fontsize=9.6,
                va="center",
                weight="bold",
            )
        for sign, key, c in [(-1, "lost", RUST), (1, "gained", GREEN)]:
            v = int(t[key])
            r.barh(i, sign * v, color=c, height=0.46)
            if v:
                r.text(
                    sign * (v - 0.22),
                    i,
                    str(v),
                    color=PAPER,
                    fontsize=10,
                    va="center",
                    ha="center",
                    weight="bold",
                )
    for ax in (l, r):
        ax.set_ylim(3.53, -0.57)
    l.set_xlim(130.8, 137.6)
    l.set_yticks(range(4), labels)
    r.set_yticks(range(4), [])
    r.set_xlim(-3.55, 3.55)
    r.set_xticks(range(-3, 4), [str(abs(n)) for n in range(-3, 4)])
    r.axvline(0, color=MUTED, lw=1)
    l.set_title("Exact records out of 144", loc="left")
    r.set_title("Lost and gained correct answers", loc="left")
    l.legend(loc="upper left", ncol=2, bbox_to_anchor=(0, -0.105), fontsize=9.8)
    r.set_xlabel("← Lost                         Gained →", labelpad=8)
    finish(
        fig,
        "figures/drift.png",
        "Matching is within each block. Repeats at the same concurrency also produced drift. The full comparison includes the repeat controls.",
    )


def context():
    table = rows("routing")
    fig, (l, r) = sheet(
        "04   /   Counterfactual replay     •     144 new incidents",
        "What does a second opinion buy?",
        "Keep old telemetry, remove it or run both variants and review disagreements. Both artifacts see the same incident IDs.",
        height=6.5,
    )
    fig.subplots_adjust(left=0.228, wspace=0.24)
    labs = {"keep": "Keep note", "drop": "Drop note", "review": "Review"}
    l.set_yticks(
        range(len(table)),
        [NAMES[row["profile"]] + "   /   " + labs[row["policy"]] for row in table],
        fontsize=10,
    )
    r.set_yticks(range(len(table)), [])
    for ax in (l, r):
        ax.set_ylim(len(table) - 0.5, -0.5)
        ax.axhline(2.5, color=INK, lw=0.8)
        ax.grid(axis="y", visible=False)
        ax.grid(axis="x")
    for i, t in enumerate(table):
        n = int(t["wrong_accepted"])
        l.barh(i, n, color=RUST, height=0.5)
        l.text(n + 0.45, i, str(n), va="center", fontsize=10, color=RUST, weight="bold")
        for offset, k, c in [
            (-0.14, "reviewed", BLUE),
            (0.14, "critical_wrong_accepted", RUST),
        ]:
            v = int(t[k])
            r.barh(i + offset, v, height=0.26, color=c)
            if v:
                r.text(
                    v + 0.45,
                    i + offset,
                    str(v),
                    color=c,
                    va="center",
                    fontsize=9.5,
                    weight="bold",
                )
    l.set_xlim(0, max(int(t["wrong_accepted"]) for t in table) * 1.18)
    r.set_xlim(0, max(2, max(int(t["reviewed"]) for t in table)) * 1.18)
    l.set_title("Wrong recommendations accepted", loc="left")
    r.set_title("Review volume and critical errors", loc="left")
    l.set_xlabel("All mistakes that reach the operator", labelpad=10)
    r.set_xlabel("Blue  •  Reviews       Red  •  Critical errors", labelpad=10)
    finish(
        fig,
        "figures/review.png",
        "Review assumes a perfect reviewer whenever the two calls disagree. Two matching wrong answers can still pass. Counts use the balanced set.",
    )


if __name__ == "__main__":
    quality()
    matrix()
    load()
    context()
