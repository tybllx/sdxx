"""Generate Nature-style preview figures (v1) using the unified low-saturation oil-painting palette.

Outputs previews strictly into `e:\\sdxx\\report\\figures\\previews\\v1\\` without touching
any existing formal figures.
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
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch, Circle
from matplotlib.lines import Line2D
import numpy as np


ROOT = Path(r"e:\sdxx")
RUNS_DIR = ROOT / "runs"
OUT_DIR = ROOT / "report" / "figures" / "previews" / "v1"
OUT_DIR.mkdir(parents=True, exist_ok=True)

# ---------------------------------------------------------------------------
# Unified Low-Saturation Oil-Painting Palette (Pure #FFFFFF Canvas)
# ---------------------------------------------------------------------------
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

# Global consistent method color semantics across all figures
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

# Global matplotlib rcParams: Arial sans-serif, TrueType PDF embedding, editable SVG text
plt.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["Arial", "Helvetica", "DejaVu Sans"],
    "axes.edgecolor": PALETTE["charcoal"],
    "axes.linewidth": 0.85,
    "axes.labelcolor": PALETTE["charcoal"],
    "axes.labelsize": 9.5,
    "axes.titlesize": 10.0,
    "axes.titlecolor": PALETTE["charcoal"],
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
    "legend.fontsize": 8.3,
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


def add_panel_label(ax: plt.Axes, letter: str, x: float = -0.11, y: float = 1.07) -> None:
    ax.text(
        x, y, letter,
        transform=ax.transAxes,
        fontsize=12.5,
        fontweight="bold",
        color=PALETTE["charcoal"],
        va="bottom",
        ha="left",
    )


def save_figure(fig: plt.Figure, stem: str, also_svg: bool = False) -> None:
    fig.savefig(OUT_DIR / f"{stem}.pdf", bbox_inches="tight", pad_inches=0.08)
    fig.savefig(OUT_DIR / f"{stem}.png", dpi=300, bbox_inches="tight", pad_inches=0.08)
    if also_svg:
        fig.savefig(OUT_DIR / f"{stem}.svg", bbox_inches="tight", pad_inches=0.08)
    plt.close(fig)


# ===========================================================================
# Figure 1: Dual-Track RSI & EvoHarness Isolation Architecture (SVG + PDF + PNG)
# ===========================================================================
def draw_box(
    ax: plt.Axes,
    x: float,
    y: float,
    w: float,
    h: float,
    title: str,
    subtitle: str = "",
    facecolor: str = "#FFFFFF",
    edgecolor: str = "#2C313A",
    lw: float = 1.0,
    title_color: str = "#2C313A",
    sub_color: str = "#555B66",
    linestyle: str = "-",
    radius: float = 0.14,
) -> None:
    box = FancyBboxPatch(
        (x, y), w, h,
        boxstyle=f"round,pad=0.02,rounding_size={radius}",
        facecolor=facecolor,
        edgecolor=edgecolor,
        linewidth=lw,
        linestyle=linestyle,
        zorder=3,
    )
    ax.add_patch(box)
    if subtitle:
        ax.text(x + w / 2, y + h * 0.65, title, ha="center", va="center",
                fontsize=8.6, fontweight="bold", color=title_color, zorder=4)
        ax.text(x + w / 2, y + h * 0.30, subtitle, ha="center", va="center",
                fontsize=7.3, color=sub_color, zorder=4)
    else:
        ax.text(x + w / 2, y + h / 2, title, ha="center", va="center",
                fontsize=8.6, fontweight="bold", color=title_color, zorder=4)


def draw_arrow(
    ax: plt.Axes,
    p1: Tuple[float, float],
    p2: Tuple[float, float],
    color: str = "#2C313A",
    lw: float = 1.05,
    rad: float = 0.0,
    ls: str = "-",
) -> None:
    arr = FancyArrowPatch(
        p1, p2,
        connectionstyle=f"arc3,rad={rad}",
        arrowstyle="-|>,head_length=4.5,head_width=2.6",
        color=color,
        linewidth=lw,
        linestyle=ls,
        zorder=5,
        shrinkA=2,
        shrinkB=2,
    )
    ax.add_patch(arr)


def plot_fig1_architecture() -> None:
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.4, 4.7), gridspec_kw={"width_ratios": [1.0, 1.38]})
    for ax in (ax1, ax2):
        ax.axis("off")

    # ---- Panel a: Unified Dual-Track RSI Framework ----
    ax1.set_xlim(0, 10)
    ax1.set_ylim(0, 8.2)
    ax1.text(0.0, 7.95, "a", fontsize=12.5, fontweight="bold", color=PALETTE["charcoal"], va="top", ha="left")
    ax1.text(0.55, 7.92, "Dual-Track RSI Framework", fontsize=10.0, fontweight="bold", color=PALETTE["charcoal"], va="top", ha="left")

    # Subtle outer frame for system state
    draw_box(ax1, 0.5, 5.55, 4.1, 1.45, r"System State $\mathcal{S}_t$", r"Weights $\theta_t$  +  Harness $\mathcal{H}_t$",
             facecolor="#F6F7FA", edgecolor=PALETTE["slate"], lw=1.15)
    draw_box(ax1, 5.6, 5.55, 3.9, 1.45, r"Verifier $V$", r"Deterministic Score & Trace",
             facecolor="#F3F7F2", edgecolor=PALETTE["moss"], lw=1.15)

    # Track A (Parameter) & Track B (Harness)
    draw_box(ax1, 0.5, 3.05, 4.1, 1.45, r"Parameter Track $\theta_t \to \theta_{t+1}$", "STaR · ReST · RLVR · AZR · SEAL",
             facecolor="#F6F8FC", edgecolor=PALETTE["slate_light"], lw=1.0, title_color=PALETTE["slate"])
    draw_box(ax1, 5.6, 3.05, 3.9, 1.45, r"Harness Track $\mathcal{H}_t \to \mathcal{H}_{t+1}$", "ADAS · AFlow · DGM · SICA",
             facecolor="#FDF5F2", edgecolor=PALETTE["terracotta"], lw=1.15, title_color=PALETTE["terracotta_dark"])

    # Acceptance & Archive
    draw_box(ax1, 1.35, 0.75, 7.3, 1.35, r"Safety Gate & Archive Operator $\mathcal{A}$",
             r"Compliance $\Phi=1$  ·  Cost Regularization  ·  Rollback",
             facecolor="#FAF8F4", edgecolor=PALETTE["charcoal"], lw=1.0)

    # Arrows
    draw_arrow(ax1, (4.65, 6.28), (5.55, 6.28), color=PALETTE["charcoal"])
    ax1.text(5.1, 6.52, r"$\tau_t$", ha="center", va="bottom", fontsize=8.0)

    draw_arrow(ax1, (6.5, 5.52), (3.3, 4.55), color=PALETTE["slate"], rad=0.10)
    ax1.text(3.95, 5.36, "Scalar Reward", ha="center", va="center", fontsize=7.3, color=PALETTE["slate"])

    draw_arrow(ax1, (7.6, 5.52), (7.6, 4.55), color=PALETTE["terracotta"])
    ax1.text(8.48, 5.05, "Execution\nTrace", ha="center", va="center", fontsize=7.3, color=PALETTE["terracotta_dark"])

    draw_arrow(ax1, (2.55, 3.02), (3.4, 2.13), color=PALETTE["slate"])
    draw_arrow(ax1, (7.55, 3.02), (6.7, 2.13), color=PALETTE["terracotta"])

    # Feedback return line on far left
    ax1.plot([1.32, 0.18, 0.18, 0.45], [1.42, 1.42, 6.28, 6.28], color=PALETTE["terracotta_dark"], lw=1.05, zorder=2)
    draw_arrow(ax1, (0.28, 6.28), (0.48, 6.28), color=PALETTE["terracotta_dark"])
    ax1.text(0.32, 2.55, r"$\mathcal{S}_{t+1}$", ha="left", va="center", fontsize=8.2, color=PALETTE["terracotta_dark"], fontweight="bold")

    # ---- Panel b: EvoHarness Pipeline & Trusted Isolation Boundary ----
    ax2.set_xlim(0, 14.0)
    ax2.set_ylim(0, 8.2)
    ax2.text(0.0, 7.95, "b", fontsize=12.5, fontweight="bold", color=PALETTE["charcoal"], va="top", ha="left")
    ax2.text(0.55, 7.92, "EvoHarness Closed Loop & Split Isolation", fontsize=10.0, fontweight="bold", color=PALETTE["charcoal"], va="top", ha="left")

    # Inner evolution region background
    inner_bg = FancyBboxPatch(
        (0.25, 0.45), 9.15, 6.85,
        boxstyle="round,pad=0.05,rounding_size=0.18",
        facecolor="#FCFBF9",
        edgecolor=PALETTE["terracotta_light"],
        linewidth=0.95,
        linestyle="--",
        zorder=1,
    )
    ax2.add_patch(inner_bg)
    ax2.text(0.50, 7.05, "Inner Evolution Loop", fontsize=7.8, fontweight="bold", color=PALETTE["terracotta_dark"])

    # Held-out isolation region background
    iso_bg = FancyBboxPatch(
        (10.20, 0.45), 3.60, 6.85,
        boxstyle="round,pad=0.05,rounding_size=0.18",
        facecolor="#F7F8FB",
        edgecolor=PALETTE["slate_light"],
        linewidth=0.95,
        linestyle="--",
        zorder=1,
    )
    ax2.add_patch(iso_bg)
    ax2.text(10.45, 7.05, "Isolated Evaluation", fontsize=7.8, fontweight="bold", color=PALETTE["slate"])

    # Inner loop nodes
    draw_box(ax2, 0.60, 5.20, 3.25, 1.30, "Archive DAG", "UCB Parent Selection",
             facecolor="#FDF5F2", edgecolor=PALETTE["terracotta"], lw=1.1, title_color=PALETTE["terracotta_dark"])
    draw_box(ax2, 5.15, 5.20, 3.90, 1.30, "Meta-Improver", "Rewrite harness.py",
             facecolor="#FFFFFF", edgecolor=PALETTE["terracotta"], lw=1.1, title_color=PALETTE["terracotta_dark"])
    draw_box(ax2, 5.15, 3.05, 3.90, 1.30, "AST Safety Gate", "Allowlist · Anti-Hack · LOC Cap",
             facecolor="#FAF6ED", edgecolor=PALETTE["olive"], lw=1.1, title_color="#6E6522")
    draw_box(ax2, 0.60, 3.05, 3.25, 1.30, "Budgeted Sandbox", "Frozen Base LLM · Subprocess",
             facecolor="#F3F7F2", edgecolor=PALETTE["moss"], lw=1.1, title_color=PALETTE["moss"])
    draw_box(ax2, 0.60, 0.90, 3.25, 1.25, r"$D_{\mathrm{evo}}$ Evaluator", "18 Tasks · Trace & Fitness",
             facecolor="#FFFFFF", edgecolor=PALETTE["moss"], lw=1.0)
    draw_box(ax2, 5.15, 0.90, 3.90, 1.25, "Accept or Rollback", "Stepping-Stone Filter",
             facecolor="#FFFFFF", edgecolor=PALETTE["charcoal"], lw=1.0)

    # Arrows inside inner loop
    draw_arrow(ax2, (3.90, 5.85), (5.10, 5.85), color=PALETTE["terracotta"])
    draw_arrow(ax2, (7.10, 5.17), (7.10, 4.38), color=PALETTE["charcoal"])
    draw_arrow(ax2, (5.10, 3.70), (3.90, 3.70), color=PALETTE["olive"])
    ax2.text(4.50, 3.88, "Pass", ha="center", va="bottom", fontsize=7.1, color=PALETTE["olive"])
    draw_arrow(ax2, (2.22, 3.02), (2.22, 2.18), color=PALETTE["moss"])
    draw_arrow(ax2, (3.90, 1.52), (5.10, 1.52), color=PALETTE["charcoal"])
    # Clean central channel return arrow from Accept/Rollback to Archive DAG
    draw_arrow(ax2, (5.12, 1.95), (3.72, 5.15), color=PALETTE["terracotta_dark"], rad=-0.06)
    ax2.text(4.82, 2.52, "Archive", ha="left", va="center", fontsize=7.1, color=PALETTE["terracotta_dark"])

    # Isolated evaluation blocks on right
    draw_box(ax2, 10.50, 4.95, 3.00, 1.35, r"$D_{\mathrm{val}}$ Monitor", "12 Tasks · No Trace Leak",
             facecolor="#FFFFFF", edgecolor=PALETTE["slate"], lw=1.05, title_color=PALETTE["slate"])
    draw_box(ax2, 10.50, 2.90, 3.00, 1.35, r"$D_{\mathrm{test,ID}}$", "24 Tasks · Held-Out",
             facecolor="#FFFFFF", edgecolor=PALETTE["slate"], lw=1.05, title_color=PALETTE["slate"])
    draw_box(ax2, 10.50, 0.90, 3.00, 1.35, r"$D_{\mathrm{test,OOD}}$", "16 Debug Tasks · Held-Out",
             facecolor="#FDF5F2", edgecolor=PALETTE["terracotta_dark"], lw=1.05, title_color=PALETTE["terracotta_dark"])

    # One-way dashed transfer arrows across boundary (NO reverse arrows!)
    draw_arrow(ax2, (9.10, 5.62), (10.45, 5.62), color=PALETTE["ref"], ls="--", lw=0.95)
    draw_arrow(ax2, (9.10, 1.52), (10.45, 3.55), color=PALETTE["slate"], ls="--", lw=0.95, rad=-0.10)
    draw_arrow(ax2, (9.10, 1.45), (10.45, 1.55), color=PALETTE["terracotta_dark"], ls="--", lw=0.95)
    ax2.text(9.82, 4.45, "One-Way Only", ha="center", va="center", fontsize=6.9, color=PALETTE["fog_dark"], rotation=90)

    plt.tight_layout(w_pad=1.2)
    save_figure(fig, "fig1_architecture", also_svg=True)


# ===========================================================================
# Figure 2: Multi-Generation Evolutionary Dynamics & Goodhart Drift
# ===========================================================================
def plot_fig2_evolution_dynamics() -> None:
    specs = [
        ("full_seed42", "EvoHarness", METHOD_COLORS["EvoHarness"], "-", "o", 2.2, 5.2),
        ("full_seed123", "EvoHarness s123", METHOD_COLORS["EvoHarness s123"], "--", "s", 1.7, 4.6),
        ("no_archive_seed42", "No Archive", METHOD_COLORS["No Archive"], "-.", "^", 1.75, 4.8),
        ("no_trace_seed42", "No Trace", METHOD_COLORS["No Trace"], ":", "D", 1.85, 4.5),
        ("no_penalty_seed42", "No Penalty", METHOD_COLORS["No Penalty"], "--", "v", 1.75, 4.8),
    ]

    # Compute real Gen-0 mean & SD across all 5 runs
    g0_evo, g0_val = [], []
    histories = {}
    for rname, *_ in specs:
        h = load_json(RUNS_DIR / rname / "history.json")
        histories[rname] = h
        g0_evo.append(h[0]["best_evo_pass"] * 100.0)
        g0_val.append(float(h[0]["best_val_pass_overall"]) * 100.0)

    evo_m, evo_s = float(np.mean(g0_evo)), float(np.std(g0_evo, ddof=1))
    val_m, val_s = float(np.mean(g0_val)), float(np.std(g0_val, ddof=1))

    fig, axes = plt.subplots(1, 3, figsize=(13.4, 3.85))
    for ax in axes:
        style_axes(ax, grid_axis="y")

    # Gen-0 reference bands on Panels a & b
    axes[0].axhspan(evo_m - evo_s, evo_m + evo_s, color=PALETTE["fog_light"], alpha=0.55, zorder=1)
    axes[0].axhline(evo_m, color=PALETTE["slate"], linestyle="--", linewidth=0.9, alpha=0.8, zorder=1)

    axes[1].axhspan(val_m - val_s, val_m + val_s, color=PALETTE["fog_light"], alpha=0.55, zorder=1)
    axes[1].axhline(val_m, color=PALETTE["slate"], linestyle="--", linewidth=0.9, alpha=0.8, zorder=1)

    # Overfitting drift zone on Panel c
    axes[2].axhline(0.0, color=PALETTE["ref"], linestyle="--", linewidth=0.95, zorder=1)
    axes[2].axhspan(0.0, 40.0, color=PALETTE["terracotta_light"], alpha=0.08, zorder=0)

    for rname, lbl, col, ls, mk, lw, ms in specs:
        hist = histories[rname]
        gens = [h["generation"] for h in hist]
        evo_p = [h["best_evo_pass"] * 100.0 for h in hist]
        # Passive validation score of the current best-by-evo champion at each generation
        val_best_evo = [float(h["best_node_evo_val_pass"] or 0.0) * 100.0 for h in hist]
        gap = [e - v for e, v in zip(evo_p, val_best_evo)]

        z = 4 if rname == "full_seed42" else 3
        axes[0].plot(gens, evo_p, label=lbl, color=col, ls=ls, marker=mk, lw=lw, ms=ms,
                     markeredgecolor=PALETTE["white"], markeredgewidth=0.5, zorder=z)
        axes[1].plot(gens, val_best_evo, label=lbl, color=col, ls=ls, marker=mk, lw=lw, ms=ms,
                     markeredgecolor=PALETTE["white"], markeredgewidth=0.5, zorder=z)
        axes[2].plot(gens, gap, label=lbl, color=col, ls=ls, marker=mk, lw=lw, ms=ms,
                     markeredgecolor=PALETTE["white"], markeredgewidth=0.5, zorder=z)

    # Clean titles & axis labels (no parentheses, no verbose suffixes)
    axes[0].set_title("Evolution Set", pad=8, fontweight="bold")
    axes[0].set_ylabel("Hidden Pass Rate")
    axes[0].set_ylim(66, 104)
    axes[0].set_yticks([70, 80, 90, 100])
    axes[0].set_yticklabels(["70%", "80%", "90%", "100%"])

    axes[1].set_title("Validation Set", pad=8, fontweight="bold")
    axes[1].set_ylabel("Champion Pass Rate")
    axes[1].set_ylim(45, 95)
    axes[1].set_yticks([50, 60, 70, 80, 90])
    axes[1].set_yticklabels(["50%", "60%", "70%", "80%", "90%"])

    axes[2].set_title("Generalization Gap", pad=8, fontweight="bold")
    axes[2].set_ylabel("Evolution Minus Validation")
    axes[2].set_ylim(-12, 36)
    axes[2].set_yticks([-10, 0, 10, 20, 30])
    axes[2].set_yticklabels(["−10", "0", "+10", "+20", "+30"])

    for idx, ax in enumerate(axes):
        ax.set_xlabel("Generation")
        ax.set_xticks(range(0, 7))
        ax.set_xlim(-0.25, 6.25)
        add_panel_label(ax, ["a", "b", "c"][idx], x=-0.16, y=1.06)

    handles, labels = axes[0].get_legend_handles_labels()
    g0_patch = mpatches.Patch(facecolor=PALETTE["fog_light"], edgecolor=PALETTE["slate"], linestyle="--", linewidth=0.7, label="Gen-0 Mean ± SD")
    fig.legend(handles + [g0_patch], labels + ["Gen-0 Baseline Band"],
               loc="upper center", bbox_to_anchor=(0.5, 1.08), ncol=6, handlelength=2.1, columnspacing=1.3)

    plt.tight_layout(w_pad=2.0)
    save_figure(fig, "fig2_evolution_dynamics")


# ===========================================================================
# Figure 3: Lineage DAG, Code Bloat Trajectories & Candidate Fate Composition
# ===========================================================================
def plot_fig3_bloat_and_genealogy() -> None:
    fig, axes = plt.subplots(1, 3, figsize=(13.8, 4.15), gridspec_kw={"width_ratios": [1.28, 1.15, 0.95]})

    # ---- Panel a: EvoHarness-Full (Seed 42) Genealogy DAG ----
    ax = axes[0]
    arch = load_json(RUNS_DIR / "full_seed42" / "archive.json")
    nodes = arch["nodes"]

    # Hand-balanced y positions per generation for zero overlap
    y_pos = {
        "node_00": 0.05,
        "node_01": -0.78, "node_02": 0.78,
        "node_03": 0.58,  "node_04": -0.68,
        "node_05": -0.82, "node_06": 1.05,
        "node_07": 0.35,  "node_08": -0.78,
        "node_09": -0.72, "node_10": 0.78,
        "node_11": 0.98,  "node_12": -0.40,
    }
    pos = {nid: (nodes[nid]["generation"], y_pos[nid]) for nid in arch["order"]}
    spine = {"node_00", "node_02", "node_03", "node_07", "node_10"}

    # Edges
    for nid in arch["order"]:
        pid = nodes[nid]["parent_id"]
        if pid and pid in pos:
            on_spine = (nid in spine and pid in spine)
            x0, y0 = pos[pid]
            x1, y1 = pos[nid]
            rad = 0.08 if y1 >= y0 else -0.08
            draw_arrow(
                ax, (x0 + 0.24, y0), (x1 - 0.24, y1),
                color=PALETTE["terracotta_dark"] if on_spine else PALETTE["fog_mid"],
                lw=1.65 if on_spine else 0.95,
                rad=rad,
            )

    # Nodes
    for nid in arch["order"]:
        nd = nodes[nid]
        x, y = pos[nid]
        short = "n" + str(int(nid.split("_")[1]))
        pct = f"{nd['pass_rate_evo'] * 100:.0f}%"
        if nid == "node_10":
            fc, ec, tc, lw = PALETTE["terracotta_dark"], PALETTE["terracotta_dark"], PALETTE["white"], 1.4
        elif nid in spine:
            fc, ec, tc, lw = PALETTE["terracotta"], PALETTE["terracotta_dark"], PALETTE["white"], 1.15
        elif nd["status"] == "accepted":
            fc, ec, tc, lw = PALETTE["terracotta_light"], PALETTE["terracotta"], PALETTE["charcoal"], 1.0
        else:
            fc, ec, tc, lw = PALETTE["fog_light"], PALETTE["fog_dark"], PALETTE["charcoal"], 0.9

        box = FancyBboxPatch(
            (x - 0.26, y - 0.24), 0.52, 0.48,
            boxstyle="round,pad=0.02,rounding_size=0.12",
            facecolor=fc, edgecolor=ec, linewidth=lw, zorder=4,
        )
        ax.add_patch(box)
        ax.text(x, y + 0.06, short, ha="center", va="center", fontsize=7.6, fontweight="bold", color=tc, zorder=5)
        ax.text(x, y - 0.11, pct, ha="center", va="center", fontsize=6.7, color=tc, zorder=5)

    ax.set_xlim(-0.55, 6.55)
    ax.set_ylim(-1.62, 1.55)
    ax.set_xticks(range(0, 7))
    ax.set_yticks([])
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_visible(False)
    ax.set_xlabel("Generation")
    ax.set_title("EvoHarness Lineage", pad=8, fontweight="bold")
    add_panel_label(ax, "a", x=-0.06, y=1.06)

    leg_a = [
        mpatches.Patch(facecolor=PALETTE["terracotta_dark"], edgecolor=PALETTE["terracotta_dark"], label="Best"),
        mpatches.Patch(facecolor=PALETTE["terracotta"], edgecolor=PALETTE["terracotta_dark"], label="Accepted Spine"),
        mpatches.Patch(facecolor=PALETTE["fog_light"], edgecolor=PALETTE["fog_dark"], label="Rolled Back"),
    ]
    ax.legend(handles=leg_a, loc="lower left", ncol=3, fontsize=7.4, handlelength=1.1, columnspacing=0.8)

    # ---- Panel b: Code Bloat (LOC) Trajectories & All Candidate Points ----
    ax2 = axes[1]
    style_axes(ax2, grid_axis="y")
    bloat_specs = [
        ("full_seed42", "EvoHarness", METHOD_COLORS["EvoHarness"], "-", "o", 2.1),
        ("no_archive_seed42", "No Archive", METHOD_COLORS["No Archive"], "-.", "^", 1.75),
        ("no_penalty_seed42", "No Penalty", METHOD_COLORS["No Penalty"], "--", "v", 1.9),
    ]
    rng = random.Random(7)
    for rname, lbl, col, ls, mk, lw in bloat_specs:
        hist = load_json(RUNS_DIR / rname / "history.json")
        arch_r = load_json(RUNS_DIR / rname / "archive.json")
        # Scatter all proposed nodes with non-zero LOC
        xs, ys = [], []
        for nid in arch_r["order"]:
            nd = arch_r["nodes"][nid]
            if nd["loc"] > 0 and nd["generation"] >= 1:
                xs.append(nd["generation"] + rng.uniform(-0.14, 0.14))
                ys.append(nd["loc"])
        ax2.scatter(xs, ys, color=col, alpha=0.32, s=22, edgecolors="none", zorder=2)

        gens = [h["generation"] for h in hist]
        locs = [h["best_loc"] for h in hist]
        ax2.plot(gens, locs, label=lbl, color=col, ls=ls, marker=mk, lw=lw, ms=4.8,
                 markeredgecolor=PALETTE["white"], markeredgewidth=0.45, zorder=4)

    ax2.axhline(160, color=PALETTE["ref"], linestyle=":", linewidth=1.05, zorder=1)
    ax2.axhline(450, color=PALETTE["terracotta_dark"], linestyle="--", linewidth=1.05, zorder=1)
    ax2.text(6.22, 146, "Soft Threshold 160", fontsize=7.2, color=PALETTE["fog_dark"], ha="right", va="top")
    ax2.text(0.05, 460, "Hard Cap 450", fontsize=7.2, color=PALETTE["terracotta_dark"])

    ax2.set_xlabel("Generation")
    ax2.set_ylabel("Lines of Code")
    ax2.set_title("Code Length Trajectory", pad=8, fontweight="bold")
    ax2.set_xticks(range(0, 7))
    ax2.set_xlim(-0.3, 6.35)
    ax2.set_ylim(20, 515)
    ax2.legend(loc="upper left", bbox_to_anchor=(0.0, 0.87), fontsize=7.6)
    add_panel_label(ax2, "b", x=-0.16, y=1.06)

    # ---- Panel c: Candidate Outcome Composition (100% Stacked Horizontal Bars) ----
    ax3 = axes[2]
    style_axes(ax3, grid_axis="x")
    run_order = [
        ("full_seed42", "EvoHarness"),
        ("full_seed123", "EvoHarness s123"),
        ("no_archive_seed42", "No Archive"),
        ("no_trace_seed42", "No Trace"),
        ("no_penalty_seed42", "No Penalty"),
    ]
    rows = []
    ylbls = []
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
        ax3.barh(y, pct_arr[:, j], left=left, height=0.56, color=cat_cols[j], edgecolor=PALETTE["white"], linewidth=0.7, label=cat_lbls[j], zorder=3)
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
    ax3.set_title("Mutation Outcomes", pad=8, fontweight="bold")
    ax3.legend(loc="upper center", bbox_to_anchor=(0.48, -0.18), ncol=2, fontsize=7.4, handlelength=1.1, columnspacing=0.8)
    add_panel_label(ax3, "c", x=-0.28, y=1.06)

    plt.tight_layout(w_pad=1.6)
    save_figure(fig, "fig3_bloat_and_genealogy")


# ===========================================================================
# Figure 4: Compute Economics Pareto Frontier + Per-Task Token Distributions
# ===========================================================================
def bootstrap_ci(vals: List[float], n_boot: int = 3000, seed: int = 42) -> Tuple[float, float, float]:
    rng = random.Random(seed)
    n = len(vals)
    m = float(np.mean(vals))
    boots = [sum(vals[rng.randrange(n)] for _ in range(n)) / n for _ in range(n_boot)]
    boots.sort()
    return m, boots[int(0.025 * n_boot)], boots[int(0.975 * n_boot)]


def plot_fig4_pareto_and_tokens() -> None:
    ev = load_json(RUNS_DIR / "final_test_evaluation.json")
    methods = ev["methods"]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.2, 4.55), gridspec_kw={"width_ratios": [1.12, 1.05]})
    style_axes(ax1, grid_axis="both")
    style_axes(ax2, grid_axis="x")

    # ---- Panel a: OOD & Overall Efficiency-Accuracy Trade-off with Iso-Efficiency Contours ----
    # Plot Overall 40-task Pass Rate vs Mean Tokens with 95% Bootstrap CIs and LOC-scaled markers
    # Iso-efficiency contour lines: F = Acc - 0.05 * (Tokens / 16000)
    xs_grid = np.linspace(500, 7200, 120)
    for f_level in [0.75, 0.80, 0.85, 0.90, 0.95]:
        ys_iso = (f_level + 0.05 * (xs_grid / 16000.0)) * 100.0
        ax1.plot(xs_grid, ys_iso, color=PALETTE["grid"], linestyle="--", linewidth=0.85, zorder=1)
        if 72 <= ys_iso[-1] <= 98:
            ax1.text(7050, ys_iso[-1] + 0.3, f"{f_level:.2f}", fontsize=6.9, color=PALETTE["ref"], ha="right", va="bottom")

    m_specs = [
        ("H0_Naive_ZeroShot", "Zero-Shot", "o", (8, 5)),
        ("Baseline_BestOfN_6", "Best-of-N", "s", (8, 4)),
        ("Baseline_Fixed_Reflexion", "Reflexion", "D", (8, -9)),
        ("Ref_Thinking_ZeroShot", "Thinking", "^", (8, -10)),
        ("Evolved_full_seed42", "EvoHarness", "o", (-68, 7)),
        ("Evolved_full_seed123", "EvoHarness s123", "s", (8, -4)),
        ("Evolved_no_archive_seed42", "No Archive", "^", (8, 5)),
        ("Evolved_no_trace_seed42", "No Trace", "D", (8, -5)),
        ("Evolved_no_penalty_seed42", "No Penalty", "v", (8, -10)),
    ]

    frontier_pts = []
    for mk, lbl, shape, offset in m_specs:
        md = methods[mk]
        all_tasks = md["test_id"]["per_task"] + md["test_ood"]["per_task"]
        acc_vals = [100.0 if t["passed_hidden"] else 0.0 for t in all_tasks]
        tok_vals = [float(t["total_tokens"]) for t in all_tasks]
        acc_m, acc_lo, acc_hi = bootstrap_ci(acc_vals, seed=42)
        tok_m, tok_lo, tok_hi = bootstrap_ci(tok_vals, seed=42)
        col = METHOD_COLORS[lbl]
        loc = md["loc"]
        sz = 42 + (loc / 362.0) * 145

        # Subtle SE / CI whiskers (using +/- 1 SE so chart stays clean and uncluttered)
        acc_se = float(np.std(acc_vals, ddof=1) / math.sqrt(len(acc_vals)))
        tok_se = float(np.std(tok_vals, ddof=1) / math.sqrt(len(tok_vals)))
        ax1.errorbar(
            tok_m, acc_m, xerr=tok_se, yerr=acc_se,
            fmt="none", ecolor=col, elinewidth=0.95, alpha=0.45, capsize=2.2, zorder=3,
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
        frontier_pts.append((tok_m, acc_m))

    # Pareto frontier line (non-dominated: lower tokens, higher accuracy)
    frontier_pts.sort(key=lambda p: (p[0], -p[1]))
    nd_pts = []
    cur_max = -1.0
    for t_m, a_m in frontier_pts:
        if a_m >= cur_max - 1e-6:
            nd_pts.append((t_m, a_m))
            cur_max = max(cur_max, a_m)
    if len(nd_pts) >= 2:
        ax1.plot([p[0] for p in nd_pts], [p[1] for p in nd_pts],
                 color=PALETTE["terracotta_dark"], linestyle="--", linewidth=1.1, alpha=0.65, zorder=2)

    # Compact LOC bubble-size legend inside lower right
    size_handles = [
        Line2D([0], [0], marker="o", color="w", markerfacecolor=PALETTE["fog_light"],
               markeredgecolor=PALETTE["charcoal"], markersize=math.sqrt(42 + (l / 362.0) * 145), label=f"{l} LOC")
        for l in (60, 180, 360)
    ]
    ax1.legend(handles=size_handles, loc="lower right", ncol=3, handletextpad=0.3, columnspacing=0.8, fontsize=7.6)

    ax1.set_xlim(500, 7250)
    ax1.set_ylim(65.5, 98)
    ax1.set_yticks([70, 75, 80, 85, 90, 95])
    ax1.set_yticklabels(["70%", "75%", "80%", "85%", "90%", "95%"])
    ax1.set_xlabel("Mean Tokens")
    ax1.set_ylabel("Held-Out Pass Rate")
    ax1.set_title("Accuracy–Compute Trade-Off", pad=8, fontweight="bold")
    add_panel_label(ax1, "a", x=-0.14, y=1.06)

    # ---- Panel b: Per-Task Token Distribution Across 40 Held-Out Tasks ----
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

    # Reference vertical budget walls
    ax2.axvline(8192, color=PALETTE["moss"], linestyle="--", linewidth=0.95, alpha=0.75, zorder=1)
    ax2.axvline(16000, color=PALETTE["terracotta_dark"], linestyle=":", linewidth=1.0, alpha=0.75, zorder=1)
    ax2.text(8350, -0.42, "8,192", fontsize=7.2, color=PALETTE["moss"], va="top")
    ax2.text(15800, -0.42, "16,000", fontsize=7.2, color=PALETTE["terracotta_dark"], ha="right", va="top")

    for row_idx, (mk, lbl) in enumerate(dist_methods):
        md = methods[mk]
        tasks = md["test_id"]["per_task"] + md["test_ood"]["per_task"]
        pass_toks = [t["total_tokens"] for t in tasks if t["passed_hidden"]]
        fail_toks = [t["total_tokens"] for t in tasks if not t["passed_hidden"]]
        all_toks = pass_toks + fail_toks

        q25, med, q75 = np.percentile(all_toks, [25, 50, 75])
        # Subtle IQR bar & median tick
        ax2.plot([q25, q75], [row_idx, row_idx], color=PALETTE["charcoal"], linewidth=2.6, alpha=0.35, zorder=2, solid_capstyle="round")
        ax2.plot([med, med], [row_idx - 0.18, row_idx + 0.18], color=PALETTE["charcoal"], linewidth=1.7, zorder=4)

        # Jittered pass points (calm muted)
        yp = [row_idx + rng2.uniform(-0.18, 0.18) for _ in pass_toks]
        ax2.scatter(pass_toks, yp, s=16, color=PALETTE["slate_light"], alpha=0.58, edgecolors="none", zorder=3)

        # Jittered fail points (high-contrast terracotta)
        yf = [row_idx + rng2.uniform(-0.16, 0.16) for _ in fail_toks]
        ax2.scatter(fail_toks, yf, s=26, color=PALETTE["terracotta"], marker="D",
                    edgecolors=PALETTE["charcoal"], linewidths=0.55, zorder=5)

    ax2.set_yticks(y_coords)
    ax2.set_yticklabels([lbl for _, lbl in dist_methods])
    ax2.invert_yaxis()
    ax2.set_xlim(0, 17500)
    ax2.set_xticks([0, 4000, 8000, 12000, 16000])
    ax2.set_xticklabels(["0", "4k", "8k", "12k", "16k"])
    ax2.set_xlabel("Per-Task Token Usage")
    ax2.set_title("Token Allocation Distribution", pad=8, fontweight="bold")

    leg_b = [
        Line2D([0], [0], marker="o", color="w", markerfacecolor=PALETTE["slate_light"], markersize=5.5, label="Pass"),
        Line2D([0], [0], marker="D", color="w", markerfacecolor=PALETTE["terracotta"], markeredgecolor=PALETTE["charcoal"], markeredgewidth=0.5, markersize=5.2, label="Fail"),
        Line2D([0], [0], color=PALETTE["charcoal"], lw=2.2, alpha=0.45, label="IQR & Median"),
    ]
    ax2.legend(handles=leg_b, loc="upper center", bbox_to_anchor=(0.50, -0.17), ncol=3, fontsize=7.6, columnspacing=1.1)
    add_panel_label(ax2, "b", x=-0.20, y=1.06)

    plt.tight_layout(w_pad=2.2)
    save_figure(fig, "fig4_pareto_and_tokens")


# ===========================================================================
# Figure 5: 40-Task Oncoprint Outcome Matrix & OOD Public–Hidden Dumbbell Gap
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

    # Classify each task outcome into 4 crisp states:
    # 0 = Pass, 1 = Public Pass / Hidden Fail, 2 = Public Fail (Logic/Runtime), 3 = Cap/Syntax/Security
    def classify_cell(rec: Dict[str, Any]) -> int:
        if rec["passed_hidden"]:
            return 0
        et = rec["hidden_error_type"]
        if et in ("EmptyCode", "SyntaxError", "SecurityViolation", "TimeoutError"):
            return 3
        if rec["passed_public"]:
            return 1
        return 2

    # Build ordered task IDs sorted by pass rate ascending (hardest first within ID and OOD blocks)
    id_ids = [t["task_id"] for t in methods["H0_Naive_ZeroShot"]["test_id"]["per_task"]]
    ood_ids = [t["task_id"] for t in methods["H0_Naive_ZeroShot"]["test_ood"]["per_task"]]

    def sort_by_difficulty(tids: List[str], split_key: str) -> List[str]:
        counts = {}
        for tid in tids:
            c = 0
            for mk, _ in row_specs:
                rec = next(r for r in methods[mk][split_key]["per_task"] if r["task_id"] == tid)
                if rec["passed_hidden"]:
                    c += 1
            counts[tid] = c
        return sorted(tids, key=lambda x: (counts[x], x))

    id_sorted = sort_by_difficulty(id_ids, "test_id")
    ood_sorted = sort_by_difficulty(ood_ids, "test_ood")

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.8, 4.35), gridspec_kw={"width_ratios": [1.85, 0.85]})

    # ---- Panel a: 40-Task Oncoprint Matrix ----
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

    for ri, (mk, lbl) in enumerate(row_specs):
        id_map = {r["task_id"]: r for r in methods[mk]["test_id"]["per_task"]}
        ood_map = {r["task_id"]: r for r in methods[mk]["test_ood"]["per_task"]}
        for tid in id_sorted:
            st = classify_cell(id_map[tid])
            rect = mpatches.Rectangle((col_x[tid], ri), 0.88, 0.80, facecolor=state_colors[st],
                                      edgecolor=PALETTE["white"], linewidth=0.65, zorder=3)
            ax1.add_patch(rect)
        for tid in ood_sorted:
            st = classify_cell(ood_map[tid])
            rect = mpatches.Rectangle((col_x[tid], ri), 0.88, 0.80, facecolor=state_colors[st],
                                      edgecolor=PALETTE["white"], linewidth=0.65, zorder=3)
            ax1.add_patch(rect)

    # Subtle separator divider & split group headers
    sep_x = len(id_sorted) + gap_x / 2.0 - 0.06
    ax1.axvline(sep_x, color=PALETTE["ref"], linestyle="--", linewidth=0.85, zorder=2)
    ax1.text(len(id_sorted) / 2.0, -0.45, "In-Distribution", ha="center", va="bottom", fontsize=8.8, fontweight="bold", color=PALETTE["charcoal"])
    ax1.text(len(id_sorted) + gap_x + len(ood_sorted) / 2.0, -0.45, "Out-of-Distribution", ha="center", va="bottom", fontsize=8.8, fontweight="bold", color=PALETTE["terracotta_dark"])

    # Horizontal divider separating Baselines vs Evolved runs
    ax1.axhline(3.92, color=PALETTE["charcoal"], linestyle="-", linewidth=0.75, alpha=0.45, zorder=4)

    all_ticks_x = [col_x[t] + 0.44 for t in id_sorted + ood_sorted]
    all_tick_lbls = [t.replace("test_id_", "i").replace("test_ood_", "d") for t in id_sorted + ood_sorted]
    ax1.set_xticks(all_ticks_x)
    ax1.set_xticklabels(all_tick_lbls, rotation=90, fontsize=6.6)
    ax1.set_yticks([i + 0.40 for i in range(len(row_specs))])
    ax1.set_yticklabels([lbl for _, lbl in row_specs], fontsize=8.5)
    ax1.set_xlim(-0.3, len(id_sorted) + gap_x + len(ood_sorted) + 0.2)
    ax1.set_ylim(len(row_specs) + 0.05, -0.9)
    for sp in ("top", "right", "left", "bottom"):
        ax1.spines[sp].set_visible(False)
    ax1.tick_params(axis="both", length=0)
    add_panel_label(ax1, "a", x=-0.10, y=1.06)

    leg_mat = [
        mpatches.Patch(facecolor=PALETTE["pass_tint"], edgecolor=PALETTE["fog_mid"], label="Pass"),
        mpatches.Patch(facecolor=PALETTE["sand"], edgecolor="none", label="Public Pass Only"),
        mpatches.Patch(facecolor=PALETTE["terracotta"], edgecolor="none", label="Logic / Runtime Fail"),
        mpatches.Patch(facecolor=PALETTE["slate"], edgecolor="none", label="Cap / Syntax / Security"),
    ]
    ax1.legend(handles=leg_mat, loc="upper center", bbox_to_anchor=(0.50, -0.17), ncol=4, fontsize=7.8, handlelength=1.1, columnspacing=1.1)

    # ---- Panel b: OOD Public vs. Hidden Pass Rate Dumbbell Plot ----
    style_axes(ax2, grid_axis="x")
    y2 = np.arange(len(row_specs))
    for ri, (mk, lbl) in enumerate(row_specs):
        ood = methods[mk]["test_ood"]
        pub = ood["public_pass_rate"] * 100.0
        hid = ood["hidden_pass_rate"] * 100.0
        col = METHOD_COLORS[lbl]
        ax2.plot([hid, pub], [ri, ri], color=PALETTE["fog_dark"], linewidth=1.6, zorder=2)
        ax2.scatter(hid, ri, s=56, color=col, edgecolors=PALETTE["charcoal"], linewidths=0.75, zorder=4)
        ax2.scatter(pub, ri, s=50, facecolors=PALETTE["white"], edgecolors=col, linewidths=1.35, zorder=4)

    ax2.axhline(3.5, color=PALETTE["charcoal"], linestyle="-", linewidth=0.75, alpha=0.45, zorder=1)
    ax2.set_yticks(y2)
    ax2.set_yticklabels([])
    ax2.set_ylim(7.65, -1.30)
    ax2.set_xlim(70, 104)
    ax2.set_xticks([75, 80, 85, 90, 95, 100])
    ax2.set_xticklabels(["75%", "80%", "85%", "90%", "95%", "100%"])
    ax2.set_xlabel("OOD Pass Rate")
    ax2.set_title("OOD Public–Hidden Gap", pad=12, fontweight="bold")

    leg_db = [
        Line2D([0], [0], marker="o", color="w", markerfacecolor=PALETTE["terracotta"], markeredgecolor=PALETTE["charcoal"], markersize=6.2, label="Hidden"),
        Line2D([0], [0], marker="o", color="w", markerfacecolor=PALETTE["white"], markeredgecolor=PALETTE["terracotta"], markeredgewidth=1.3, markersize=6.0, label="Public"),
    ]
    ax2.legend(handles=leg_db, loc="upper center", bbox_to_anchor=(0.50, -0.17), ncol=2, fontsize=7.8)
    add_panel_label(ax2, "b", x=-0.10, y=1.06)

    plt.tight_layout(w_pad=1.0)
    save_figure(fig, "fig5_task_matrix_and_errors")


def main() -> None:
    plot_fig1_architecture()
    plot_fig2_evolution_dynamics()
    plot_fig3_bloat_and_genealogy()
    plot_fig4_pareto_and_tokens()
    plot_fig5_task_matrix_and_errors()
    print(f"All 5 v1 preview figures saved to: {OUT_DIR}")


if __name__ == "__main__":
    main()
