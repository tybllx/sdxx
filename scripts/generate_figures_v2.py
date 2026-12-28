"""Generate refined Nature-style preview figures (v2) for Figs 2-5.

Changes from v1:
- Removed all internal panel titles (moved to LaTeX captions).
- Fig 2: Refined marker layering & line hierarchy so overlapping curves remain crisp; tightened aspect ratio.
- Fig 3: Circular/well-proportioned lineage nodes with exact perimeter-to-perimeter routing (fixing same-gen
  vertical arrows n3->n4 and n7->n8), complete legend, minimal numeric threshold labels, highlighted >450 LOC cap hits.
- Fig 4: Removed misleading flat Pareto line (kept mathematically rigorous iso-efficiency contours),
  method-colored IQR bars in Panel b, cleaner label spacing and margins.
- Fig 5: Exact shared y-coordinate system guaranteeing 0-pixel row alignment between Panel a Oncoprint
  and Panel b OOD Public-Hidden dumbbell; aligned bottom legends.

Outputs strictly to `e:\\sdxx\\report\\figures\\previews\\v2\\` (preserving v1 history).
"""

from __future__ import annotations

import json
import math
import random
from pathlib import Path
from typing import Any, Dict, List, Tuple

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch
from matplotlib.lines import Line2D
import numpy as np


ROOT = Path(r"e:\sdxx")
RUNS_DIR = ROOT / "runs"
OUT_DIR = ROOT / "report" / "figures" / "previews" / "v2"
OUT_DIR.mkdir(parents=True, exist_ok=True)

# Unified low-saturation oil-painting palette (#FFFFFF canvas)
PALETTE = {
    "terracotta": "#C46542",
    "terracotta_dark": "#863B20",
    "terracotta_light": "#DF9B80",
    "moss": "#557A4B",
    "moss_light": "#9BB491",
    "slate": "#5D6EA3",
    "slate_light": "#8B98C0",
    "olive": "#A4983F",
    "sand": "#C99563",
    "rose": "#B87F90",
    "fog_light": "#DCE0EA",
    "fog_mid": "#B3BBD1",
    "fog_dark": "#8E96A8",
    "charcoal": "#2C313A",
    "grid": "#E8E3DA",
    "ref": "#9A9EA9",
    "white": "#FFFFFF",
    "pass_tint": "#EDF2EA",
}

METHOD_COLORS = {
    "EvoHarness": PALETTE["terracotta"],
    "EvoHarness s123": PALETTE["terracotta_light"],
    "Zero-Shot": PALETTE["slate"],
    "Best-of-N": PALETTE["slate_light"],
    "Reflexion": PALETTE["moss_light"],
    "Thinking": PALETTE["moss"],
    "No Archive": PALETTE["sand"],
    "No Trace": PALETTE["rose"],
    "No Penalty": PALETTE["olive"],
}

plt.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["Arial", "Helvetica", "DejaVu Sans"],
    "axes.edgecolor": PALETTE["charcoal"],
    "axes.linewidth": 0.85,
    "axes.labelcolor": PALETTE["charcoal"],
    "axes.labelsize": 9.5,
    "xtick.color": PALETTE["charcoal"],
    "ytick.color": PALETTE["charcoal"],
    "xtick.direction": "out",
    "ytick.direction": "out",
    "xtick.major.size": 3.5,
    "ytick.major.size": 3.5,
    "xtick.major.width": 0.8,
    "ytick.major.width": 0.8,
    "xtick.labelsize": 8.5,
    "ytick.labelsize": 8.5,
    "text.color": PALETTE["charcoal"],
    "figure.facecolor": PALETTE["white"],
    "axes.facecolor": PALETTE["white"],
    "savefig.facecolor": PALETTE["white"],
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
    "svg.fonttype": "none",
    "legend.frameon": False,
    "legend.fontsize": 8.2,
})


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def style_axes(ax: plt.Axes, grid_axis: str = "y") -> None:
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_color(PALETTE["charcoal"])
    ax.spines["bottom"].set_color(PALETTE["charcoal"])
    ax.set_axisbelow(True)
    if grid_axis:
        ax.grid(axis=grid_axis, color=PALETTE["grid"], linewidth=0.65, linestyle="-", zorder=0)


def add_panel_label(ax: plt.Axes, letter: str, x: float = -0.14, y: float = 1.04) -> None:
    ax.text(
        x, y, letter,
        transform=ax.transAxes,
        fontsize=12.5,
        fontweight="bold",
        color=PALETTE["charcoal"],
        va="bottom",
        ha="left",
    )


def save_figure(fig: plt.Figure, stem: str) -> None:
    fig.savefig(OUT_DIR / f"{stem}.pdf", bbox_inches="tight", pad_inches=0.07)
    fig.savefig(OUT_DIR / f"{stem}.png", dpi=300, bbox_inches="tight", pad_inches=0.07)
    plt.close(fig)


# ===========================================================================
# Figure 2: Multi-Generation Evolutionary Dynamics & Goodhart Gap (No Titles)
# ===========================================================================
def plot_fig2_evolution_dynamics() -> None:
    specs = [
        ("full_seed42", "EvoHarness", METHOD_COLORS["EvoHarness"], "-", "o", 2.25, 5.4, 5),
        ("full_seed123", "EvoHarness s123", METHOD_COLORS["EvoHarness s123"], "--", "s", 1.70, 4.7, 3),
        ("no_archive_seed42", "No Archive", METHOD_COLORS["No Archive"], "-.", "^", 1.75, 4.9, 3),
        ("no_penalty_seed42", "No Penalty", METHOD_COLORS["No Penalty"], "--", "v", 1.75, 5.2, 3),
        ("no_trace_seed42", "No Trace", METHOD_COLORS["No Trace"], ":", "D", 1.95, 4.3, 4),
    ]

    g0_evo, g0_val = [], []
    histories = {}
    for rname, *_ in specs:
        h = load_json(RUNS_DIR / rname / "history.json")
        histories[rname] = h
        g0_evo.append(h[0]["best_evo_pass"] * 100.0)
        g0_val.append(float(h[0]["best_val_pass_overall"]) * 100.0)

    evo_m, evo_s = float(np.mean(g0_evo)), float(np.std(g0_evo, ddof=1))
    val_m, val_s = float(np.mean(g0_val)), float(np.std(g0_val, ddof=1))

    fig, axes = plt.subplots(1, 3, figsize=(13.2, 3.55))
    for ax in axes:
        style_axes(ax, grid_axis="y")

    # Gen-0 reference bands on Panels a & b
    axes[0].axhspan(evo_m - evo_s, evo_m + evo_s, color=PALETTE["fog_light"], alpha=0.52, zorder=1)
    axes[0].axhline(evo_m, color=PALETTE["slate"], linestyle="--", linewidth=0.9, alpha=0.82, zorder=1)

    axes[1].axhspan(val_m - val_s, val_m + val_s, color=PALETTE["fog_light"], alpha=0.52, zorder=1)
    axes[1].axhline(val_m, color=PALETTE["slate"], linestyle="--", linewidth=0.9, alpha=0.82, zorder=1)

    # Zero reference + subtle warm positive drift zone on Panel c
    axes[2].axhline(0.0, color=PALETTE["ref"], linestyle="--", linewidth=0.95, zorder=1)
    axes[2].axhspan(0.0, 38.0, color=PALETTE["terracotta_light"], alpha=0.07, zorder=0)

    for rname, lbl, col, ls, mk, lw, ms, zo in specs:
        hist = histories[rname]
        gens = [h["generation"] for h in hist]
        evo_p = [h["best_evo_pass"] * 100.0 for h in hist]
        val_p = [float(h["best_node_evo_val_pass"] or 0.0) * 100.0 for h in hist]
        gap = [e - v for e, v in zip(evo_p, val_p)]

        # Open marker for No Penalty to remain clearly distinct when overlapping No Trace
        mfc = PALETTE["white"] if rname == "no_penalty_seed42" else col
        mec = col if rname == "no_penalty_seed42" else PALETTE["white"]
        mew = 1.15 if rname == "no_penalty_seed42" else 0.55

        for ax, ys in ((axes[0], evo_p), (axes[1], val_p), (axes[2], gap)):
            ax.plot(gens, ys, label=lbl, color=col, ls=ls, marker=mk, lw=lw, ms=ms,
                    markerfacecolor=mfc, markeredgecolor=mec, markeredgewidth=mew, zorder=zo)

    axes[0].set_ylabel("Evolution Pass Rate")
    axes[0].set_ylim(66, 103.5)
    axes[0].set_yticks([70, 80, 90, 100])
    axes[0].set_yticklabels(["70%", "80%", "90%", "100%"])

    axes[1].set_ylabel("Validation Pass Rate")
    axes[1].set_ylim(45, 92)
    axes[1].set_yticks([50, 60, 70, 80, 90])
    axes[1].set_yticklabels(["50%", "60%", "70%", "80%", "90%"])

    axes[2].set_ylabel("Generalization Gap")
    axes[2].set_ylim(-11, 35)
    axes[2].set_yticks([-10, 0, 10, 20, 30])
    axes[2].set_yticklabels(["−10%", "0%", "+10%", "+20%", "+30%"])

    for idx, ax in enumerate(axes):
        ax.set_xlabel("Generation")
        ax.set_xticks(range(0, 7))
        ax.set_xlim(-0.25, 6.25)
        add_panel_label(ax, ["a", "b", "c"][idx], x=-0.16, y=1.03)

    handles, labels = axes[0].get_legend_handles_labels()
    g0_patch = mpatches.Patch(facecolor=PALETTE["fog_light"], edgecolor="none", label="Gen-0 Band")
    fig.legend(handles + [g0_patch], labels + ["Gen-0 Band"],
               loc="upper center", bbox_to_anchor=(0.5, 1.07), ncol=6, handlelength=2.1, columnspacing=1.35)

    plt.tight_layout(w_pad=2.1)
    save_figure(fig, "fig2_evolution_dynamics")


# ===========================================================================
# Figure 3: Lineage DAG, Code Bloat Trajectories & Candidate Outcomes (No Titles)
# ===========================================================================
def _connect_nodes(
    ax: plt.Axes,
    p0: Tuple[float, float],
    p1: Tuple[float, float],
    rx: float,
    ry: float,
    color: str,
    lw: float,
) -> None:
    x0, y0 = p0
    x1, y1 = p1
    dx, dy = x1 - x0, y1 - y0
    if abs(dx) < 1e-6:
        # Same-generation vertical parent -> child edge
        sgn = 1.0 if dy > 0 else -1.0
        start = (x0, y0 + sgn * ry)
        end = (x1, y1 - sgn * ry)
        rad = 0.0
    else:
        # Perimeter-to-perimeter smooth curve
        angle = math.atan2(dy, dx)
        start = (x0 + rx * math.cos(angle), y0 + ry * math.sin(angle))
        end = (x1 - rx * math.cos(angle), y1 - ry * math.sin(angle))
        rad = 0.09 if dy >= 0 else -0.09
    arr = FancyArrowPatch(
        start, end,
        connectionstyle=f"arc3,rad={rad}",
        arrowstyle="-|>,head_length=4.2,head_width=2.3",
        color=color,
        linewidth=lw,
        zorder=3,
        shrinkA=1.5,
        shrinkB=1.5,
    )
    ax.add_patch(arr)


def plot_fig3_bloat_and_genealogy() -> None:
    fig, axes = plt.subplots(1, 3, figsize=(13.6, 3.85), gridspec_kw={"width_ratios": [1.30, 1.15, 0.95]})

    # ---- Panel a: EvoHarness Lineage DAG ----
    ax = axes[0]
    arch = load_json(RUNS_DIR / "full_seed42" / "archive.json")
    nodes = arch["nodes"]

    y_pos = {
        "node_00": 0.05,
        "node_01": -0.78, "node_02": 0.72,
        "node_03": 0.56,  "node_04": -0.68,
        "node_05": -0.82, "node_06": 1.08,
        "node_07": 0.36,  "node_08": -0.78,
        "node_09": -0.72, "node_10": 0.78,
        "node_11": 1.02,  "node_12": -0.34,
    }
    pos = {nid: (float(nodes[nid]["generation"]), y_pos[nid]) for nid in arch["order"]}
    spine = {"node_00", "node_02", "node_03", "node_07", "node_10"}

    # Compact well-proportioned node half-dimensions (data units)
    rx, ry = 0.30, 0.21

    for nid in arch["order"]:
        pid = nodes[nid]["parent_id"]
        if pid and pid in pos:
            on_spine = (nid in spine and pid in spine)
            _connect_nodes(
                ax, pos[pid], pos[nid], rx, ry,
                color=PALETTE["terracotta_dark"] if on_spine else PALETTE["fog_mid"],
                lw=1.65 if on_spine else 0.95,
            )

    for nid in arch["order"]:
        nd = nodes[nid]
        x, y = pos[nid]
        short = "n" + str(int(nid.split("_")[1]))
        pct = f"{nd['pass_rate_evo'] * 100:.0f}%"
        if nid == "node_10":
            fc, ec, tc, lw = PALETTE["terracotta_dark"], PALETTE["terracotta_dark"], PALETTE["white"], 1.35
        elif nid in spine:
            fc, ec, tc, lw = PALETTE["terracotta"], PALETTE["terracotta_dark"], PALETTE["white"], 1.1
        elif nd["status"] == "accepted":
            fc, ec, tc, lw = PALETTE["terracotta_light"], PALETTE["terracotta"], PALETTE["charcoal"], 1.0
        else:
            fc, ec, tc, lw = PALETTE["fog_light"], PALETTE["fog_dark"], PALETTE["charcoal"], 0.9

        box = FancyBboxPatch(
            (x - rx, y - ry), 2 * rx, 2 * ry,
            boxstyle="round,pad=0.01,rounding_size=0.11",
            facecolor=fc, edgecolor=ec, linewidth=lw, zorder=4,
        )
        ax.add_patch(box)
        ax.text(x, y + 0.055, short, ha="center", va="center", fontsize=7.5, fontweight="bold", color=tc, zorder=5)
        ax.text(x, y - 0.095, pct, ha="center", va="center", fontsize=6.6, color=tc, zorder=5)

    ax.set_xlim(-0.55, 6.55)
    ax.set_ylim(-1.28, 1.42)
    ax.set_xticks(range(0, 7))
    ax.set_yticks([])
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_visible(False)
    ax.set_xlabel("Generation")
    add_panel_label(ax, "a", x=-0.05, y=1.03)

    leg_a = [
        mpatches.Patch(facecolor=PALETTE["terracotta_dark"], edgecolor=PALETTE["terracotta_dark"], label="Champion"),
        mpatches.Patch(facecolor=PALETTE["terracotta"], edgecolor=PALETTE["terracotta_dark"], label="Spine"),
        mpatches.Patch(facecolor=PALETTE["terracotta_light"], edgecolor=PALETTE["terracotta"], label="Accepted"),
        mpatches.Patch(facecolor=PALETTE["fog_light"], edgecolor=PALETTE["fog_dark"], label="Rolled Back"),
    ]
    ax.legend(handles=leg_a, loc="upper center", bbox_to_anchor=(0.50, -0.20), ncol=4, fontsize=7.4, handlelength=1.0, columnspacing=0.85)

    # ---- Panel b: Code Length Trajectory & Cap Violations ----
    ax2 = axes[1]
    style_axes(ax2, grid_axis="y")
    bloat_specs = [
        ("full_seed42", "EvoHarness", METHOD_COLORS["EvoHarness"], "-", "o", 2.15),
        ("no_archive_seed42", "No Archive", METHOD_COLORS["No Archive"], "-.", "^", 1.75),
        ("no_penalty_seed42", "No Penalty", METHOD_COLORS["No Penalty"], "--", "v", 1.90),
    ]
    rng = random.Random(7)
    for rname, lbl, col, ls, mk, lw in bloat_specs:
        hist = load_json(RUNS_DIR / rname / "history.json")
        arch_r = load_json(RUNS_DIR / rname / "archive.json")
        xs_ok, ys_ok, xs_cap, ys_cap = [], [], [], []
        for nid in arch_r["order"]:
            nd = arch_r["nodes"][nid]
            if nd["loc"] > 0 and nd["generation"] >= 1:
                jx = nd["generation"] + rng.uniform(-0.13, 0.13)
                if nd["loc"] > 450:
                    xs_cap.append(jx); ys_cap.append(nd["loc"])
                else:
                    xs_ok.append(jx); ys_ok.append(nd["loc"])
        if xs_ok:
            ax2.scatter(xs_ok, ys_ok, color=col, alpha=0.30, s=20, edgecolors="none", zorder=2)
        if xs_cap:
            ax2.scatter(xs_cap, ys_cap, facecolors=PALETTE["white"], edgecolors=PALETTE["terracotta_dark"],
                        marker="D", s=34, linewidths=1.2, zorder=5)

        gens = [h["generation"] for h in hist]
        locs = [h["best_loc"] for h in hist]
        ax2.plot(gens, locs, label=lbl, color=col, ls=ls, marker=mk, lw=lw, ms=4.8,
                 markeredgecolor=PALETTE["white"], markeredgewidth=0.45, zorder=4)

    ax2.axhline(160, color=PALETTE["ref"], linestyle=":", linewidth=1.0, zorder=1)
    ax2.axhline(450, color=PALETTE["terracotta_dark"], linestyle="--", linewidth=1.0, zorder=1)
    ax2.text(6.30, 160, "160", fontsize=7.4, color=PALETTE["fog_dark"], ha="left", va="center")
    ax2.text(6.30, 450, "450", fontsize=7.4, color=PALETTE["terracotta_dark"], ha="left", va="center")

    ax2.set_xlabel("Generation")
    ax2.set_ylabel("Lines of Code")
    ax2.set_xticks(range(0, 7))
    ax2.set_xlim(-0.3, 6.35)
    ax2.set_ylim(25, 510)
    cap_handle = Line2D([0], [0], marker="D", color="w", markerfacecolor=PALETTE["white"],
                        markeredgecolor=PALETTE["terracotta_dark"], markeredgewidth=1.1, markersize=4.8, label="Cap Exceeded")
    h2, l2 = ax2.get_legend_handles_labels()
    ax2.legend(handles=h2 + [cap_handle], loc="upper center", bbox_to_anchor=(0.50, -0.20), ncol=2, fontsize=7.4, handlelength=1.8, columnspacing=0.9)
    add_panel_label(ax2, "b", x=-0.16, y=1.03)

    # ---- Panel c: Candidate Outcome Composition ----
    ax3 = axes[2]
    style_axes(ax3, grid_axis="x")
    run_order = [
        ("full_seed42", "EvoHarness"),
        ("full_seed123", "EvoHarness s123"),
        ("no_archive_seed42", "No Archive"),
        ("no_trace_seed42", "No Trace"),
        ("no_penalty_seed42", "No Penalty"),
    ]
    rows, ylbls = [], []
    for rname, lbl in run_order:
        a = load_json(RUNS_DIR / rname / "archive.json")
        cands = [a["nodes"][nid] for nid in a["order"] if a["nodes"][nid]["generation"] >= 1]
        n_acc = sum(1 for n in cands if n["status"] == "accepted")
        n_sub = sum(1 for n in cands if n["status"] == "evaluated_suboptimal")
        n_sec = sum(1 for n in cands if n["status"] == "rejected_gate" and any("Disallowed" in v or "Reward" in v for v in n["gate_violations"]))
        n_bloat = sum(1 for n in cands if n["status"] == "rejected_gate") - n_sec
        rows.append([n_acc, n_sub, n_bloat, n_sec])
        ylbls.append(lbl)

    arr = np.array(rows, dtype=float)
    pct_arr = arr / arr.sum(axis=1, keepdims=True) * 100.0
    y = np.arange(len(ylbls))
    cat_cols = [PALETTE["moss"], PALETTE["fog_light"], PALETTE["sand"], PALETTE["terracotta_dark"]]
    cat_lbls = ["Accepted", "Rolled Back", "Gate: Bloat", "Gate: Security"]

    left = np.zeros(len(ylbls))
    for j in range(4):
        ax3.barh(y, pct_arr[:, j], left=left, height=0.55, color=cat_cols[j], edgecolor=PALETTE["white"], linewidth=0.7, label=cat_lbls[j], zorder=3)
        for i in range(len(ylbls)):
            cnt = int(arr[i, j])
            if cnt >= 1:
                tc = PALETTE["white"] if j in (0, 3) else PALETTE["charcoal"]
                ax3.text(left[i] + pct_arr[i, j] / 2.0, y[i], str(cnt), ha="center", va="center", fontsize=7.6, fontweight="bold", color=tc, zorder=4)
        left += pct_arr[:, j]

    ax3.set_yticks(y)
    ax3.set_yticklabels(ylbls)
    ax3.invert_yaxis()
    ax3.set_xlim(0, 100)
    ax3.set_xticks([0, 25, 50, 75, 100])
    ax3.set_xticklabels(["0%", "25%", "50%", "75%", "100%"])
    ax3.set_xlabel("Share of Proposals")
    ax3.legend(loc="upper center", bbox_to_anchor=(0.48, -0.20), ncol=2, fontsize=7.4, handlelength=1.0, columnspacing=0.8)
    add_panel_label(ax3, "c", x=-0.28, y=1.03)

    plt.tight_layout(w_pad=1.8)
    save_figure(fig, "fig3_bloat_and_genealogy")


# ===========================================================================
# Figure 4: Accuracy-Compute Iso-Efficiency & Per-Task Token Distributions (No Titles)
# ===========================================================================
def plot_fig4_pareto_and_tokens() -> None:
    ev = load_json(RUNS_DIR / "final_test_evaluation.json")
    methods = ev["methods"]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.2, 4.15), gridspec_kw={"width_ratios": [1.12, 1.05]})
    style_axes(ax1, grid_axis="both")
    style_axes(ax2, grid_axis="x")

    # ---- Panel a: Held-Out Pass Rate vs Mean Tokens with Iso-Efficiency Contours ----
    xs_grid = np.linspace(500, 7250, 120)
    for f_level in [0.75, 0.80, 0.85, 0.90, 0.95]:
        ys_iso = (f_level + 0.05 * (xs_grid / 16000.0)) * 100.0
        ax1.plot(xs_grid, ys_iso, color=PALETTE["grid"], linestyle="--", linewidth=0.9, zorder=1)
        if 70 <= ys_iso[-1] <= 98:
            ax1.text(7120, ys_iso[-1] + 0.28, f"{f_level:.2f}", fontsize=7.0, color=PALETTE["ref"], ha="right", va="bottom")

    m_specs = [
        ("H0_Naive_ZeroShot", "Zero-Shot", "o", (8, 5)),
        ("Baseline_BestOfN_6", "Best-of-N", "s", (8, 4)),
        ("Baseline_Fixed_Reflexion", "Reflexion", "D", (8, -9)),
        ("Ref_Thinking_ZeroShot", "Thinking", "^", (8, -10)),
        ("Evolved_full_seed42", "EvoHarness", "o", (-68, 6)),
        ("Evolved_full_seed123", "EvoHarness s123", "s", (8, -4)),
        ("Evolved_no_archive_seed42", "No Archive", "^", (8, 5)),
        ("Evolved_no_trace_seed42", "No Trace", "D", (8, -5)),
        ("Evolved_no_penalty_seed42", "No Penalty", "v", (8, -10)),
    ]

    for mk, lbl, shape, offset in m_specs:
        md = methods[mk]
        all_tasks = md["test_id"]["per_task"] + md["test_ood"]["per_task"]
        acc_vals = [100.0 if t["passed_hidden"] else 0.0 for t in all_tasks]
        tok_vals = [float(t["total_tokens"]) for t in all_tasks]
        acc_m = float(np.mean(acc_vals))
        tok_m = float(np.mean(tok_vals))
        acc_se = float(np.std(acc_vals, ddof=1) / math.sqrt(len(acc_vals)))
        tok_se = float(np.std(tok_vals, ddof=1) / math.sqrt(len(tok_vals)))
        col = METHOD_COLORS[lbl]
        loc = md["loc"]
        sz = 44 + (loc / 362.0) * 145

        ax1.errorbar(
            tok_m, acc_m, xerr=tok_se, yerr=acc_se,
            fmt="none", ecolor=col, elinewidth=0.9, alpha=0.38, capsize=1.9, zorder=3,
        )
        ax1.scatter(
            tok_m, acc_m, s=sz, color=col, marker=shape,
            edgecolors=PALETTE["charcoal"], linewidths=0.85, zorder=5,
        )
        ax1.annotate(
            lbl, (tok_m, acc_m), xytext=offset, textcoords="offset points",
            fontsize=8.0, fontweight="bold" if lbl == "EvoHarness" else "normal",
            color=PALETTE["terracotta_dark"] if lbl == "EvoHarness" else PALETTE["charcoal"],
            zorder=6,
        )

    size_handles = [
        Line2D([0], [0], marker="o", color="w", markerfacecolor=PALETTE["fog_light"],
               markeredgecolor=PALETTE["charcoal"], markersize=math.sqrt(44 + (l / 362.0) * 145), label=f"{l} LOC")
        for l in (60, 180, 360)
    ]
    ax1.legend(handles=size_handles, loc="upper center", bbox_to_anchor=(0.50, -0.17), ncol=3, handletextpad=0.35, columnspacing=1.1, fontsize=7.8)

    ax1.set_xlim(500, 7250)
    ax1.set_ylim(66, 98)
    ax1.set_yticks([70, 75, 80, 85, 90, 95])
    ax1.set_yticklabels(["70%", "75%", "80%", "85%", "90%", "95%"])
    ax1.set_xlabel("Mean Tokens")
    ax1.set_ylabel("Held-Out Pass Rate")
    add_panel_label(ax1, "a", x=-0.14, y=1.03)

    # ---- Panel b: Per-Task Token Distribution ----
    dist_methods = [
        ("H0_Naive_ZeroShot", "Zero-Shot"),
        ("Baseline_BestOfN_6", "Best-of-N"),
        ("Baseline_Fixed_Reflexion", "Reflexion"),
        ("Ref_Thinking_ZeroShot", "Thinking"),
        ("Evolved_full_seed42", "EvoHarness"),
        ("Evolved_no_penalty_seed42", "No Penalty"),
    ]
    rng2 = random.Random(19)
    y_coords = np.arange(len(dist_methods))

    ax2.axvline(8192, color=PALETTE["moss"], linestyle="--", linewidth=0.95, alpha=0.75, zorder=1)
    ax2.axvline(16000, color=PALETTE["terracotta_dark"], linestyle=":", linewidth=1.0, alpha=0.75, zorder=1)
    ax2.text(8350, -0.52, "8,192", fontsize=7.3, color=PALETTE["moss"], va="bottom")
    ax2.text(15850, -0.52, "16,000", fontsize=7.3, color=PALETTE["terracotta_dark"], ha="right", va="bottom")

    for row_idx, (mk, lbl) in enumerate(dist_methods):
        md = methods[mk]
        tasks = md["test_id"]["per_task"] + md["test_ood"]["per_task"]
        pass_toks = [t["total_tokens"] for t in tasks if t["passed_hidden"]]
        fail_toks = [t["total_tokens"] for t in tasks if not t["passed_hidden"]]
        all_toks = pass_toks + fail_toks

        q25, med, q75 = np.percentile(all_toks, [25, 50, 75])
        mcol = METHOD_COLORS[lbl]
        ax2.plot([q25, q75], [row_idx, row_idx], color=mcol, linewidth=3.0, alpha=0.50, zorder=2, solid_capstyle="round")
        ax2.plot([med, med], [row_idx - 0.19, row_idx + 0.19], color=PALETTE["charcoal"], linewidth=1.7, zorder=4)

        yp = [row_idx + rng2.uniform(-0.18, 0.18) for _ in pass_toks]
        ax2.scatter(pass_toks, yp, s=16, color=PALETTE["slate_light"], alpha=0.55, edgecolors="none", zorder=3)

        yf = [row_idx + rng2.uniform(-0.16, 0.16) for _ in fail_toks]
        ax2.scatter(fail_toks, yf, s=26, color=PALETTE["terracotta"], marker="D",
                    edgecolors=PALETTE["charcoal"], linewidths=0.55, zorder=5)

    ax2.set_yticks(y_coords)
    ax2.set_yticklabels([lbl for _, lbl in dist_methods])
    ax2.set_ylim(len(dist_methods) - 0.45, -0.65)
    ax2.set_xlim(0, 17500)
    ax2.set_xticks([0, 4000, 8000, 12000, 16000])
    ax2.set_xticklabels(["0", "4k", "8k", "12k", "16k"])
    ax2.set_xlabel("Per-Task Token Usage")

    leg_b = [
        Line2D([0], [0], marker="o", color="w", markerfacecolor=PALETTE["slate_light"], markersize=5.5, label="Pass"),
        Line2D([0], [0], marker="D", color="w", markerfacecolor=PALETTE["terracotta"], markeredgecolor=PALETTE["charcoal"], markeredgewidth=0.5, markersize=5.2, label="Fail"),
        Line2D([0], [0], color=PALETTE["charcoal"], lw=2.2, alpha=0.50, label="IQR & Median"),
    ]
    ax2.legend(handles=leg_b, loc="upper center", bbox_to_anchor=(0.50, -0.17), ncol=3, fontsize=7.8, columnspacing=1.1)
    add_panel_label(ax2, "b", x=-0.20, y=1.03)

    plt.tight_layout(w_pad=2.2)
    save_figure(fig, "fig4_pareto_and_tokens")


# ===========================================================================
# Figure 5: 40-Task Oncoprint Matrix & OOD Public-Hidden Dumbbell (No Titles)
# ===========================================================================
def plot_fig5_task_matrix_and_errors() -> None:
    ev = load_json(RUNS_DIR / "final_test_evaluation.json")
    methods = ev["methods"]

    row_specs = [
        ("H0_Naive_ZeroShot", "Zero-Shot"),
        ("Baseline_BestOfN_6", "Best-of-N"),
        ("Baseline_Fixed_Reflexion", "Reflexion"),
        ("Ref_Thinking_ZeroShot", "Thinking"),
        ("Evolved_full_seed42", "EvoHarness"),
        ("Evolved_no_archive_seed42", "No Archive"),
        ("Evolved_no_trace_seed42", "No Trace"),
        ("Evolved_no_penalty_seed42", "No Penalty"),
    ]

    def classify_cell(rec: Dict[str, Any]) -> int:
        if rec["passed_hidden"]:
            return 0
        et = rec["hidden_error_type"]
        if et in ("EmptyCode", "SyntaxError", "SecurityViolation", "TimeoutError"):
            return 3
        if rec["passed_public"]:
            return 1
        return 2

    id_ids = [t["task_id"] for t in methods["H0_Naive_ZeroShot"]["test_id"]["per_task"]]
    ood_ids = [t["task_id"] for t in methods["H0_Naive_ZeroShot"]["test_ood"]["per_task"]]

    def sort_by_difficulty(tids: List[str], split_key: str) -> List[str]:
        counts = {}
        for tid in tids:
            c = sum(
                1 for mk, _ in row_specs
                if next(r for r in methods[mk][split_key]["per_task"] if r["task_id"] == tid)["passed_hidden"]
            )
            counts[tid] = c
        return sorted(tids, key=lambda x: (counts[x], x))

    id_sorted = sort_by_difficulty(id_ids, "test_id")
    ood_sorted = sort_by_difficulty(ood_ids, "test_ood")

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.6, 4.05), gridspec_kw={"width_ratios": [1.88, 0.84]})

    state_colors = {
        0: PALETTE["pass_tint"],
        1: PALETTE["sand"],
        2: PALETTE["terracotta"],
        3: PALETTE["slate"],
    }

    gap_x = 1.15
    col_x = {}
    for ci, tid in enumerate(id_sorted):
        col_x[tid] = ci
    for ci, tid in enumerate(ood_sorted):
        col_x[tid] = len(id_sorted) + gap_x + ci

    # EXACT shared y-coordinate system across Panel a and Panel b: row center == ri
    cell_h = 0.78
    for ri, (mk, lbl) in enumerate(row_specs):
        id_map = {r["task_id"]: r for r in methods[mk]["test_id"]["per_task"]}
        ood_map = {r["task_id"]: r for r in methods[mk]["test_ood"]["per_task"]}
        for tid in id_sorted:
            st = classify_cell(id_map[tid])
            ax1.add_patch(mpatches.Rectangle(
                (col_x[tid], ri - cell_h / 2.0), 0.86, cell_h,
                facecolor=state_colors[st], edgecolor=PALETTE["white"], linewidth=0.65, zorder=3,
            ))
        for tid in ood_sorted:
            st = classify_cell(ood_map[tid])
            ax1.add_patch(mpatches.Rectangle(
                (col_x[tid], ri - cell_h / 2.0), 0.86, cell_h,
                facecolor=state_colors[st], edgecolor=PALETTE["white"], linewidth=0.65, zorder=3,
            ))

    sep_x = len(id_sorted) + gap_x / 2.0 - 0.07
    ax1.axvline(sep_x, color=PALETTE["ref"], linestyle="--", linewidth=0.85, zorder=2)
    ax1.text(len(id_sorted) / 2.0 - 0.1, -0.62, "In-Distribution", ha="center", va="bottom",
             fontsize=8.6, fontweight="bold", color=PALETTE["charcoal"])
    ax1.text(len(id_sorted) + gap_x + len(ood_sorted) / 2.0 - 0.1, -0.62, "Out-of-Distribution",
             ha="center", va="bottom", fontsize=8.6, fontweight="bold", color=PALETTE["terracotta_dark"])

    ax1.axhline(3.5, color=PALETTE["charcoal"], linestyle="-", linewidth=0.75, alpha=0.45, zorder=4)

    all_ticks_x = [col_x[t] + 0.43 for t in id_sorted + ood_sorted]
    all_tick_lbls = [t.replace("test_id_", "i").replace("test_ood_", "d") for t in id_sorted + ood_sorted]
    ax1.set_xticks(all_ticks_x)
    ax1.set_xticklabels(all_tick_lbls, rotation=90, fontsize=6.8)
    ax1.set_yticks(list(range(len(row_specs))))
    ax1.set_yticklabels([lbl for _, lbl in row_specs], fontsize=8.5)
    ax1.set_xlim(-0.3, len(id_sorted) + gap_x + len(ood_sorted) + 0.2)
    ax1.set_ylim(7.58, -0.98)
    for sp in ("top", "right", "left", "bottom"):
        ax1.spines[sp].set_visible(False)
    ax1.tick_params(axis="both", length=0)
    add_panel_label(ax1, "a", x=-0.10, y=1.03)

    leg_mat = [
        mpatches.Patch(facecolor=PALETTE["pass_tint"], edgecolor=PALETTE["fog_mid"], label="Pass"),
        mpatches.Patch(facecolor=PALETTE["sand"], edgecolor="none", label="Public Pass Only"),
        mpatches.Patch(facecolor=PALETTE["terracotta"], edgecolor="none", label="Logic / Runtime Fail"),
        mpatches.Patch(facecolor=PALETTE["slate"], edgecolor="none", label="Cap / Syntax / Security"),
    ]
    ax1.legend(handles=leg_mat, loc="upper center", bbox_to_anchor=(0.50, -0.18), ncol=4, fontsize=7.8, handlelength=1.1, columnspacing=1.1)

    # ---- Panel b: OOD Public vs Hidden Pass Rate Dumbbell (Exact Shared Y Limits) ----
    style_axes(ax2, grid_axis="x")
    for ri, (mk, lbl) in enumerate(row_specs):
        ood = methods[mk]["test_ood"]
        pub = ood["public_pass_rate"] * 100.0
        hid = ood["hidden_pass_rate"] * 100.0
        col = METHOD_COLORS[lbl]
        ax2.plot([hid, pub], [ri, ri], color=PALETTE["fog_dark"], linewidth=1.65, zorder=2)
        ax2.scatter(hid, ri, s=58, color=col, edgecolors=PALETTE["charcoal"], linewidths=0.75, zorder=4)
        ax2.scatter(pub, ri, s=52, facecolors=PALETTE["white"], edgecolors=col, linewidths=1.35, zorder=4)

    ax2.axhline(3.5, color=PALETTE["charcoal"], linestyle="-", linewidth=0.75, alpha=0.45, zorder=1)
    ax2.set_yticks(list(range(len(row_specs))))
    ax2.set_yticklabels([])
    ax2.set_ylim(7.58, -0.98)  # Pixel-identical row alignment with Panel a!
    ax2.set_xlim(71, 103.5)
    ax2.set_xticks([75, 80, 85, 90, 95, 100])
    ax2.set_xticklabels(["75%", "80%", "85%", "90%", "95%", "100%"])
    ax2.set_xlabel("OOD Pass Rate")

    leg_db = [
        Line2D([0], [0], marker="o", color="w", markerfacecolor=PALETTE["terracotta"], markeredgecolor=PALETTE["charcoal"], markersize=6.2, label="Hidden"),
        Line2D([0], [0], marker="o", color="w", markerfacecolor=PALETTE["white"], markeredgecolor=PALETTE["terracotta"], markeredgewidth=1.35, markersize=6.0, label="Public"),
    ]
    ax2.legend(handles=leg_db, loc="upper center", bbox_to_anchor=(0.50, -0.18), ncol=2, fontsize=7.8)
    add_panel_label(ax2, "b", x=-0.10, y=1.03)

    plt.tight_layout(w_pad=0.9)
    save_figure(fig, "fig5_task_matrix_and_errors")


def main() -> None:
    plot_fig2_evolution_dynamics()
    plot_fig3_bloat_and_genealogy()
    plot_fig4_pareto_and_tokens()
    plot_fig5_task_matrix_and_errors()
    print(f"All 4 v2 preview figures saved to: {OUT_DIR}")


if __name__ == "__main__":
    main()
