"""Render Nature-style v3 preview Figures 4 & 5 (PDF + 300 DPI PNG).

Strict compliance:
- Pure #FFFFFF canvas, low-saturation oil-painting palette, Arial sans-serif, top/right spines off, outward ticks.
- ZERO internal subplot/panel titles (moved to LaTeX captions); lowercase bold a, b, c panel labels only.
- 100% real data from e:\\sdxx\\runs\\final_test_evaluation.json & hard_test_evaluation.json.
- Saves to e:\\sdxx\\report\\figures\\previews\\v3\\ (preserving v1/v2 history).
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Dict, List, Tuple

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.gridspec import GridSpec
from matplotlib.lines import Line2D
from matplotlib.patches import FancyBboxPatch, Patch
import numpy as np

ROOT = Path(r"e:\sdxx")
RUNS_DIR = ROOT / "runs"
OUT_DIR = ROOT / "report" / "figures" / "previews" / "v3"
ART_DIR = Path(r"C:\Users\Tyb\.gemini\antigravity\brain\efc5cdcf-717d-4280-8b64-68749cded34e\previews_v3")
OUT_DIR.mkdir(parents=True, exist_ok=True)
ART_DIR.mkdir(parents=True, exist_ok=True)

PALETTE = {
    "terracotta": "#C46542",
    "terracotta_dark": "#863B20",
    "terracotta_light": "#DF9B80",
    "moss": "#557A4B",
    "moss_mid": "#7B9C70",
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
}

METHOD_STYLE = {
    "Evolved_full_seed42": ("EvoHarness s42", PALETTE["terracotta"], "o", 7.2, 6),
    "Evolved_full_seed123": ("EvoHarness s123", PALETTE["terracotta_light"], "s", 6.2, 4),
    "Baseline_Fixed_Reflexion": ("Reflexion", PALETTE["moss"], "D", 6.6, 5),
    "Ref_Thinking_ZeroShot": ("Thinking", PALETTE["moss_light"], "P", 7.0, 5),
    "H0_Naive_ZeroShot": ("Zero-Shot", PALETTE["slate"], "o", 6.6, 5),
    "Baseline_BestOfN_6": ("Best-of-N", PALETTE["slate_light"], "^", 6.6, 4),
    "Evolved_no_archive_seed42": ("No Archive", PALETTE["sand"], "^", 6.0, 3),
    "Evolved_no_penalty_seed42": ("No Penalty", PALETTE["olive"], "v", 6.0, 3),
    "Evolved_no_trace_seed42": ("No Trace", PALETTE["rose"], "D", 5.8, 3),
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


def load_json(p: Path) -> Any:
    return json.loads(p.read_text(encoding="utf-8"))


def style_axes(ax: plt.Axes, grid_axis: str = "both") -> None:
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_color(PALETTE["charcoal"])
    ax.spines["bottom"].set_color(PALETTE["charcoal"])
    ax.set_axisbelow(True)
    if grid_axis:
        ax.grid(axis=grid_axis, color=PALETTE["grid"], linewidth=0.65, linestyle="-", zorder=0)


def add_panel_label(ax: plt.Axes, letter: str, x: float = -0.15, y: float = 1.03) -> None:
    ax.text(
        x, y, letter,
        transform=ax.transAxes,
        fontsize=12.5,
        fontweight="bold",
        color=PALETTE["charcoal"],
        va="bottom",
        ha="left",
    )


def wilson_ci(k: int, n: int, z: float = 1.96) -> Tuple[float, float]:
    p = k / max(1, n)
    denom = 1.0 + z * z / n
    center = (p + z * z / (2 * n)) / denom
    half = (z * math.sqrt((p * (1.0 - p) + z * z / (4 * n)) / n)) / denom
    return max(0.0, center - half) * 100.0, min(1.0, center + half) * 100.0


def save_figure(fig: plt.Figure, stem: str) -> None:
    fig.savefig(OUT_DIR / f"{stem}.pdf", bbox_inches="tight", pad_inches=0.07)
    fig.savefig(OUT_DIR / f"{stem}.png", dpi=300, bbox_inches="tight", pad_inches=0.07)
    fig.savefig(ART_DIR / f"{stem}.png", dpi=300, bbox_inches="tight", pad_inches=0.07)
    plt.close(fig)


# ===========================================================================
# Figure 4: Dual-Difficulty Transfer (Standard 40 vs Hard 30) & Regime Shift
# ===========================================================================
def plot_fig4() -> None:
    std = load_json(RUNS_DIR / "final_test_evaluation.json")["methods"]
    hrd = load_json(RUNS_DIR / "hard_test_evaluation.json")["methods"]

    fig = plt.figure(figsize=(13.6, 3.85))
    gs = GridSpec(1, 3, width_ratios=[1.12, 1.12, 0.88], wspace=0.28)
    ax_std = fig.add_subplot(gs[0, 0])
    ax_hrd = fig.add_subplot(gs[0, 1])
    ax_slp = fig.add_subplot(gs[0, 2])

    # ---- Panel a: Standard Suite (N=40) Accuracy vs Mean Tokens ----
    style_axes(ax_std, grid_axis="both")
    add_panel_label(ax_std, "a", x=-0.16, y=1.03)

    # Subtle iso-efficiency contours: acc / tok_k = const (pass% per 1k tokens)
    xs_grid = np.linspace(0.7, 7.2, 150)
    for slope, lbl_x, lbl_y, lbl_txt in [
        (40.0, 2.38, 95.8, "40"),
        (20.0, 4.78, 96.0, "20"),
        (15.0, 6.22, 94.0, "15"),
    ]:
        ys_c = slope * xs_grid
        mask = (ys_c >= 62) & (ys_c <= 99)
        ax_std.plot(xs_grid[mask], ys_c[mask], color=PALETTE["fog_mid"], linestyle=":", linewidth=0.85, zorder=1)
        ax_std.text(lbl_x, lbl_y, f"{lbl_txt}%/k", fontsize=6.8, color=PALETTE["ref"], ha="center")

    std_offsets = {
        "H0_Naive_ZeroShot": (0.15, 2.5, "left"),
        "Baseline_BestOfN_6": (0.16, 1.8, "left"),
        "Baseline_Fixed_Reflexion": (0.18, -1.6, "left"),
        "Ref_Thinking_ZeroShot": (-0.18, -0.8, "right"),
        "Evolved_full_seed42": (-0.18, 2.3, "right"),
        "Evolved_full_seed123": (0.18, -1.0, "left"),
        "Evolved_no_archive_seed42": (0.16, 1.6, "left"),
        "Evolved_no_penalty_seed42": (0.16, -2.0, "left"),
        "Evolved_no_trace_seed42": (0.20, -1.6, "left"),
    }

    for mkey, (lbl, col, mk, ms, zo) in METHOD_STYLE.items():
        if mkey not in std:
            continue
        e = std[mkey]
        x = e["overall_avg_tokens"] / 1000.0
        y = e["overall_pass_rate"] * 100.0
        k_pass = int(round(e["overall_pass_rate"] * 40))
        lo, hi = wilson_ci(k_pass, 40)
        ax_std.vlines(x, lo, hi, color=col, linewidth=1.15, alpha=0.45, zorder=zo - 1)
        ax_std.scatter([x], [y], color=col, marker=mk, s=ms**2 * 1.45,
                       edgecolors=PALETTE["white"], linewidths=0.75, zorder=zo)
        dx, dy, ha = std_offsets.get(mkey, (0.15, 1.2, "left"))
        fw = "bold" if mkey == "Evolved_full_seed42" else "normal"
        ax_std.text(x + dx, y + dy, lbl, fontsize=7.6, fontweight=fw, color=col if fw == "bold" else PALETTE["charcoal"],
                    ha=ha, va="center", zorder=zo + 2)

    ax_std.set_xlabel("Mean Tokens per Task (k)")
    ax_std.set_ylabel("Held-Out Pass Rate (%)")
    ax_std.set_xlim(0.5, 7.2)
    ax_std.set_ylim(60, 101)

    # ---- Panel b: Hard Suite (AlgoDebug-Hard, N=30) Accuracy vs Mean Tokens ----
    style_axes(ax_hrd, grid_axis="both")
    add_panel_label(ax_hrd, "b", x=-0.16, y=1.03)

    xs_h = np.linspace(1.2, 12.2, 150)
    for slope, lbl_x, lbl_y, lbl_txt in [
        (20.0, 4.1, 82.8, "20"),
        (10.0, 8.2, 82.8, "10"),
        (6.0, 11.4, 70.0, "6"),
    ]:
        ys_c = slope * xs_h
        mask = (ys_c >= 18) & (ys_c <= 86)
        ax_hrd.plot(xs_h[mask], ys_c[mask], color=PALETTE["fog_mid"], linestyle=":", linewidth=0.85, zorder=1)
        ax_hrd.text(lbl_x, lbl_y, f"{lbl_txt}%/k", fontsize=6.8, color=PALETTE["ref"], ha="center")

    hrd_offsets = {
        "H0_Naive_ZeroShot": (0.35, 3.0, "left"),
        "Baseline_BestOfN_6": (-0.30, -4.5, "right"),
        "Baseline_Fixed_Reflexion": (0.35, 3.2, "left"),
        "Ref_Thinking_ZeroShot": (0.35, -3.5, "left"),
        "Evolved_full_seed42": (-0.35, 4.0, "right"),
    }

    core_keys = [
        "H0_Naive_ZeroShot",
        "Baseline_BestOfN_6",
        "Baseline_Fixed_Reflexion",
        "Ref_Thinking_ZeroShot",
        "Evolved_full_seed42",
    ]
    for mkey in core_keys:
        e = hrd[mkey]
        lbl, col, mk, ms, zo = METHOD_STYLE[mkey]
        x = e["avg_tokens"] / 1000.0
        y = e["overall_hidden_pass"] * 100.0
        lo, hi = wilson_ci(e["overall_passed_count"], e["n_tasks"])
        ax_hrd.vlines(x, lo, hi, color=col, linewidth=1.25, alpha=0.45, zorder=zo - 1)
        ax_hrd.scatter([x], [y], color=col, marker=mk, s=ms**2 * 1.55,
                       edgecolors=PALETTE["white"], linewidths=0.8, zorder=zo)
        dx, dy, ha = hrd_offsets[mkey]
        fw = "bold" if mkey in ("Evolved_full_seed42", "Ref_Thinking_ZeroShot") else "normal"
        ax_hrd.text(x + dx, y + dy, lbl, fontsize=7.8, fontweight=fw,
                    color=col if mkey == "Evolved_full_seed42" else PALETTE["charcoal"],
                    ha=ha, va="center", zorder=zo + 2)

    ax_hrd.set_xlabel("Mean Tokens per Task (k)")
    ax_hrd.set_ylabel("Hard Pass Rate (%)")
    ax_hrd.set_xlim(1.0, 12.2)
    ax_hrd.set_ylim(16, 88)

    # ---- Panel c: Regime-Shift Paired Slopegraph (Standard 40 -> Hard 30) ----
    style_axes(ax_slp, grid_axis="y")
    ax_slp.spines["left"].set_visible(False)
    ax_slp.set_yticks([20, 40, 60, 80, 100])
    add_panel_label(ax_slp, "c", x=-0.16, y=1.03)

    ax_slp.axvline(0.0, color=PALETTE["fog_mid"], linewidth=1.0, zorder=1)
    ax_slp.axvline(1.0, color=PALETTE["fog_mid"], linewidth=1.0, zorder=1)

    # Clean non-overlapping left & right label y-coordinates with subtle leader ticks where needed
    left_label_y = {
        "H0_Naive_ZeroShot": 92.2,
        "Evolved_full_seed42": 88.2,
        "Baseline_BestOfN_6": 84.3,
        "Baseline_Fixed_Reflexion": 80.5,
        "Ref_Thinking_ZeroShot": 76.2,
    }
    right_label_y = {
        "Baseline_Fixed_Reflexion": 68.5,
        "Evolved_full_seed42": 64.2,
        "H0_Naive_ZeroShot": 59.8,
        "Baseline_BestOfN_6": 50.0,
        "Ref_Thinking_ZeroShot": 36.7,
    }

    for mkey in core_keys:
        lbl, col, mk, ms, zo = METHOD_STYLE[mkey]
        y0 = std[mkey]["overall_pass_rate"] * 100.0
        y1 = hrd[mkey]["overall_hidden_pass"] * 100.0
        lw = 2.35 if mkey in ("Evolved_full_seed42", "Ref_Thinking_ZeroShot") else 1.7
        ls = "--" if mkey == "Ref_Thinking_ZeroShot" else "-"
        ax_slp.plot([0.0, 1.0], [y0, y1], color=col, linewidth=lw, linestyle=ls, zorder=zo)
        ax_slp.scatter([0.0, 1.0], [y0, y1], color=col, marker=mk, s=36,
                       edgecolors=PALETTE["white"], linewidths=0.7, zorder=zo + 1)

        fw = "bold" if mkey == "Evolved_full_seed42" else "normal"
        tc = col if mkey == "Evolved_full_seed42" else PALETTE["charcoal"]
        ly0 = left_label_y[mkey]
        ly1 = right_label_y[mkey]
        if abs(ly0 - y0) > 1.2:
            ax_slp.plot([-0.02, -0.075], [y0, ly0], color=PALETTE["fog_mid"], linewidth=0.7, zorder=1)
        if abs(ly1 - y1) > 1.2:
            ax_slp.plot([1.02, 1.075], [y1, ly1], color=PALETTE["fog_mid"], linewidth=0.7, zorder=1)
        ax_slp.text(-0.09, ly0, f"{y0:.1f}%", ha="right", va="center",
                    fontsize=7.5, fontweight=fw, color=tc)
        ax_slp.text(1.09, ly1, f"{y1:.1f}%  {lbl}", ha="left", va="center",
                    fontsize=7.5, fontweight=fw, color=tc)

    ax_slp.set_xlim(-0.46, 1.94)
    ax_slp.set_ylim(28, 98)
    ax_slp.set_xticks([0.0, 1.0])
    ax_slp.set_xticklabels(["Standard", "Hard"], fontsize=9.0)
    ax_slp.set_ylabel("Pass Rate (%)")

    save_figure(fig, "fig4_dual_difficulty_transfer")


# ===========================================================================
# Figure 5: AlgoDebug-Hard 30-Task Forensic Matrix & Aligned Error Anatomy
# ===========================================================================
def plot_fig5() -> None:
    hrd = load_json(RUNS_DIR / "hard_test_evaluation.json")["methods"]

    row_specs = [
        ("Evolved_full_seed42", "EvoHarness s42"),
        ("Baseline_Fixed_Reflexion", "Reflexion"),
        ("H0_Naive_ZeroShot", "Zero-Shot"),
        ("Baseline_BestOfN_6", "Best-of-N"),
        ("Ref_Thinking_ZeroShot", "Thinking"),
    ]
    n_rows = len(row_specs)
    tasks = [r["task_id"] for r in hrd[row_specs[0][0]]["raw"]["per_task"]]
    n_tasks = len(tasks)

    # Identify unique passes (solved by EXACTLY 1 of the 5 methods!)
    pass_counts = []
    for ti in range(n_tasks):
        cnt = sum(1 for mk, _ in row_specs if hrd[mk]["raw"]["per_task"][ti]["passed_hidden"])
        pass_counts.append(cnt)

    # 5 diagnostic cell states
    STATE_COLORS = {
        "unique_pass": PALETTE["terracotta"],
        "shared_pass": PALETTE["moss_mid"],
        "pub_only": PALETTE["sand"],
        "pub_fail": PALETTE["fog_light"],
        "empty_code": PALETTE["rose"],
    }

    fig = plt.figure(figsize=(13.6, 3.35))
    gs = GridSpec(1, 2, width_ratios=[2.35, 1.0], wspace=0.06)
    ax_mat = fig.add_subplot(gs[0, 0])
    ax_bar = fig.add_subplot(gs[0, 1], sharey=ax_mat)

    # Exact shared vertical geometry -> 0-pixel row alignment!
    y_centers = np.arange(n_rows, dtype=float)
    cell_h = 0.64
    cell_w = 0.78
    gap_x = 0.65  # clean visual gap between hard_synth (0..14) and hard_debug (15..29)

    def x_pos(ti: int) -> float:
        return float(ti) + (gap_x if ti >= 15 else 0.0)

    # Subtle vertical divider between Synthesis (1-15) and Debugging (16-30)
    div_x = 14.5 + gap_x / 2.0
    ax_mat.axvline(div_x, color=PALETTE["ref"], linestyle="--", linewidth=0.95, zorder=1)

    row_breakdowns = []
    for ri, (mkey, _) in enumerate(row_specs):
        per_t = hrd[mkey]["raw"]["per_task"]
        counts = {"unique_pass": 0, "shared_pass": 0, "pub_only": 0, "pub_fail": 0, "empty_code": 0}
        for ti, rec in enumerate(per_t):
            if rec["passed_hidden"]:
                st = "unique_pass" if pass_counts[ti] == 1 else "shared_pass"
            elif rec["hidden_error_type"] == "EmptyCode":
                st = "empty_code"
            elif rec["passed_public"]:
                st = "pub_only"
            else:
                st = "pub_fail"
            counts[st] += 1

            cx = x_pos(ti)
            cy = y_centers[ri]
            ec = PALETTE["terracotta_dark"] if st == "unique_pass" else (PALETTE["fog_dark"] if st == "pub_fail" else PALETTE["white"])
            lw = 1.15 if st == "unique_pass" else 0.65
            rect = FancyBboxPatch(
                (cx - cell_w / 2.0, cy - cell_h / 2.0),
                cell_w, cell_h,
                boxstyle="round,pad=0.02,rounding_size=0.11",
                facecolor=STATE_COLORS[st],
                edgecolor=ec,
                linewidth=lw,
                zorder=3,
            )
            ax_mat.add_patch(rect)
        row_breakdowns.append(counts)

    ax_mat.set_xlim(-0.75, x_pos(n_tasks - 1) + 0.75)
    ax_mat.set_ylim(-0.65, n_rows - 0.35)
    ax_mat.invert_yaxis()
    ax_mat.set_yticks(y_centers)
    ax_mat.set_yticklabels([lbl for _, lbl in row_specs], fontsize=8.8)
    for tick_lbl in ax_mat.get_yticklabels():
        if tick_lbl.get_text() == "EvoHarness s42":
            tick_lbl.set_fontweight("bold")
            tick_lbl.set_color(PALETTE["terracotta"])

    xticks = [x_pos(i) for i in range(n_tasks)]
    xtick_labels = [f"{i + 1:02d}" for i in range(n_tasks)]
    ax_mat.set_xticks(xticks)
    ax_mat.set_xticklabels(xtick_labels, fontsize=7.0)
    ax_mat.set_xlabel("AlgoDebug-Hard Task Index")
    for sp in ("top", "right", "left"):
        ax_mat.spines[sp].set_visible(False)
    ax_mat.tick_params(axis="y", length=0)
    # Clean bracket labels above split boundary (just short group nouns, zero conclusions)
    ax_mat.text(x_pos(7), -0.82, "Synthesis", ha="center", va="bottom", fontsize=8.3, color=PALETTE["charcoal"])
    ax_mat.text(x_pos(22), -0.82, "Debugging", ha="center", va="bottom", fontsize=8.3, color=PALETTE["charcoal"])
    add_panel_label(ax_mat, "a", x=-0.12, y=1.06)

    # ---- Panel b: Row-Aligned Proportional Outcome Composition ----
    style_axes(ax_bar, grid_axis="x")
    ax_bar.spines["left"].set_visible(False)
    ax_bar.tick_params(axis="y", length=0, labelleft=False)
    add_panel_label(ax_bar, "b", x=-0.04, y=1.06)

    order_keys = ["unique_pass", "shared_pass", "pub_only", "pub_fail", "empty_code"]
    for ri, counts in enumerate(row_breakdowns):
        left = 0.0
        for sk in order_keys:
            val = counts[sk]
            if val > 0:
                ec = PALETTE["fog_dark"] if sk == "pub_fail" else PALETTE["white"]
                ax_bar.barh(
                    y_centers[ri], val, left=left, height=cell_h,
                    color=STATE_COLORS[sk], edgecolor=ec, linewidth=0.65, zorder=3,
                )
                if val >= 3:
                    txt_c = PALETTE["charcoal"] if sk == "pub_fail" else PALETTE["white"]
                    ax_bar.text(left + val / 2.0, y_centers[ri], str(val),
                                ha="center", va="center", fontsize=7.5, fontweight="bold", color=txt_c, zorder=4)
                left += val
        tot_pass = counts["unique_pass"] + counts["shared_pass"]
        ax_bar.text(30.7, y_centers[ri], f"{tot_pass}/30", ha="left", va="center",
                    fontsize=8.0, fontweight="bold" if ri == 0 else "normal",
                    color=PALETTE["terracotta"] if ri == 0 else PALETTE["charcoal"])

    ax_bar.set_xlim(0, 35.5)
    ax_bar.set_xticks([0, 10, 20, 30])
    ax_bar.set_xlabel("Task Count")

    # Unified single bottom legend shared cleanly across both panels
    legend_handles = [
        Patch(facecolor=STATE_COLORS["unique_pass"], edgecolor=PALETTE["terracotta_dark"], label="Unique Pass"),
        Patch(facecolor=STATE_COLORS["shared_pass"], edgecolor=PALETTE["white"], label="Shared Pass"),
        Patch(facecolor=STATE_COLORS["pub_only"], edgecolor=PALETTE["white"], label="Public-Only Fail"),
        Patch(facecolor=STATE_COLORS["pub_fail"], edgecolor=PALETTE["fog_dark"], label="Public Fail"),
        Patch(facecolor=STATE_COLORS["empty_code"], edgecolor=PALETTE["white"], label="EmptyCode"),
    ]
    fig.legend(
        handles=legend_handles,
        loc="lower center",
        bbox_to_anchor=(0.5, -0.11),
        ncol=5,
        columnspacing=1.35,
        handletextpad=0.45,
        handlelength=1.25,
    )

    save_figure(fig, "fig5_hard_forensics")


if __name__ == "__main__":
    plot_fig4()
    plot_fig5()
    print("Rendered v3 Fig 4 & Fig 5 cleanly!")
