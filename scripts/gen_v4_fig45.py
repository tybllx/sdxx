"""Render Nature-grade v4 preview Figures 4 & 5 (PDF + 300 DPI PNG).

Strict compliance with user's 5-point Nature standard:
- ZERO result numbers inside any plot (no percentages on slopegraph, no counts inside/beside bars).
- ZERO internal subplot/panel titles (lowercase bold a, b, c only).
- Nature sentence-case axis labels, unified low-saturation oil-painting palette, #FFFFFF canvas, Arial font.
- Fig 4: Unified shared y-axis (18%-102%) across Panels a, b, and c for visually faithful cross-suite comparison;
         crisp Thinking marker contrast; clean non-overlapping method labels.
- Fig 5: Difficulty-sorted Nature Oncoprint ordering within Synthesis and Debugging blocks revealing consensus
         structure, unique wins, and overthinking wall; exact 0-pixel row-aligned outcome composition without
         inline result numbers.

Saves strictly to e:\\sdxx\\report\\figures\\previews\\v4\\ (preserving v1/v2/v3 history).
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, List, Tuple

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.gridspec import GridSpec
from matplotlib.patches import FancyBboxPatch, Patch
import numpy as np

ROOT = Path(r"e:\sdxx")
RUNS_DIR = ROOT / "runs"
OUT_DIR = ROOT / "report" / "figures" / "previews" / "v4_zh"
ART_DIR = Path(r"C:\Users\Tyb\.gemini\antigravity\brain\efc5cdcf-717d-4280-8b64-68749cded34e\previews_v4_zh")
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

# (label, fill_color, edge_color, marker, size, zorder)
METHOD_STYLE = {
    "Evolved_full_seed42": ("EvoHarness s42", PALETTE["terracotta"], PALETTE["terracotta_dark"], "o", 7.2, 6),
    "Evolved_full_seed123": ("EvoHarness s123", PALETTE["terracotta_light"], PALETTE["terracotta"], "s", 6.1, 4),
    "Baseline_Fixed_Reflexion": ("Reflexion", PALETTE["moss"], PALETTE["white"], "D", 6.5, 5),
    "Ref_Thinking_ZeroShot": ("Thinking", PALETTE["moss_light"], PALETTE["moss"], "P", 7.0, 5),
    "H0_Naive_ZeroShot": ("Zero-Shot", PALETTE["slate"], PALETTE["white"], "o", 6.6, 5),
    "Baseline_BestOfN_6": ("Best-of-N", PALETTE["slate_light"], PALETTE["slate"], "^", 6.5, 4),
    "Evolved_no_archive_seed42": ("No Archive", PALETTE["sand"], PALETTE["white"], "^", 6.0, 3),
    "Evolved_no_penalty_seed42": ("No Penalty", PALETTE["olive"], PALETTE["white"], "v", 6.0, 3),
    "Evolved_no_trace_seed42": ("No Trace", PALETTE["rose"], PALETTE["white"], "D", 5.8, 3),
}

plt.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["Microsoft YaHei", "DengXian", "SimHei", "Arial"],
    "axes.unicode_minus": False,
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
# Figure 4: Unified-Scale Dual-Difficulty Transfer (Standard 40 vs Hard 30)
# ===========================================================================
def plot_fig4() -> None:
    std = load_json(RUNS_DIR / "final_test_evaluation.json")["methods"]
    hrd = load_json(RUNS_DIR / "hard_test_evaluation.json")["methods"]

    fig = plt.figure(figsize=(13.4, 3.85))
    gs = GridSpec(1, 3, width_ratios=[1.18, 1.12, 0.80], wspace=0.20)
    ax_std = fig.add_subplot(gs[0, 0])
    ax_hrd = fig.add_subplot(gs[0, 1], sharey=ax_std)
    ax_slp = fig.add_subplot(gs[0, 2], sharey=ax_std)

    y_min, y_max = 16.0, 102.0
    yticks = [20, 40, 60, 80, 100]

    # ---- Panel a: Standard Suite (N=40) ----
    style_axes(ax_std, grid_axis="both")
    add_panel_label(ax_std, "a", x=-0.15, y=1.03)

    # Subtle iso-efficiency reference rays (slopes defined in caption; zero text clutter!)
    xs_grid = np.linspace(0.5, 7.2, 160)
    for slope in (40.0, 20.0, 15.0):
        ys_c = slope * xs_grid
        mask = (ys_c >= y_min) & (ys_c <= 99.0)
        ax_std.plot(xs_grid[mask], ys_c[mask], color=PALETTE["fog_mid"], linestyle=":", linewidth=0.85, zorder=1)

    std_offsets = {
        "H0_Naive_ZeroShot": (0.16, 4.2, "left"),
        "Baseline_BestOfN_6": (0.24, 5.2, "left"),
        "Baseline_Fixed_Reflexion": (0.18, -3.5, "left"),
        "Ref_Thinking_ZeroShot": (-0.18, -2.5, "right"),
        "Evolved_full_seed42": (-0.20, 4.8, "right"),
        "Evolved_full_seed123": (0.18, -3.5, "left"),
        "Evolved_no_archive_seed42": (0.16, 3.5, "left"),
        "Evolved_no_penalty_seed42": (0.18, -4.5, "left"),
        "Evolved_no_trace_seed42": (0.34, -8.5, "left"),
    }

    for mkey, (lbl, fc, ec, mk, ms, zo) in METHOD_STYLE.items():
        if mkey not in std:
            continue
        e = std[mkey]
        x = e["overall_avg_tokens"] / 1000.0
        y = e["overall_pass_rate"] * 100.0
        k_pass = int(round(e["overall_pass_rate"] * 40))
        lo, hi = wilson_ci(k_pass, 40)
        wcol = PALETTE["moss"] if mkey == "Ref_Thinking_ZeroShot" else fc
        ax_std.vlines(x, lo, hi, color=wcol, linewidth=1.2, alpha=0.50, zorder=zo - 1)
        ax_std.scatter([x], [y], facecolor=fc, edgecolor=ec, marker=mk, s=ms**2 * 1.45,
                       linewidths=0.95, zorder=zo)
        dx, dy, ha = std_offsets[mkey]
        fw = "bold" if mkey == "Evolved_full_seed42" else "normal"
        tc = fc if fw == "bold" else PALETTE["charcoal"]
        ax_std.text(x + dx, y + dy, lbl, fontsize=7.6, fontweight=fw, color=tc,
                    ha=ha, va="center", zorder=zo + 2)

    ax_std.set_xlabel("单题平均词元数 (千)")
    ax_std.set_ylabel("留出通过率 (%)")
    ax_std.set_xlim(0.5, 7.2)
    ax_std.set_ylim(y_min, y_max)
    ax_std.set_yticks(yticks)

    # ---- Panel b: Hard Suite (AlgoDebug-Hard, N=30) ----
    style_axes(ax_hrd, grid_axis="both")
    ax_hrd.tick_params(axis="y", labelleft=False)
    add_panel_label(ax_hrd, "b", x=-0.06, y=1.03)

    xs_h = np.linspace(1.0, 12.2, 160)
    for slope in (20.0, 10.0, 6.0):
        ys_c = slope * xs_h
        mask = (ys_c >= y_min) & (ys_c <= 99.0)
        ax_hrd.plot(xs_h[mask], ys_c[mask], color=PALETTE["fog_mid"], linestyle=":", linewidth=0.85, zorder=1)

    hrd_offsets = {
        "H0_Naive_ZeroShot": (0.35, 3.8, "left"),
        "Baseline_BestOfN_6": (-0.32, -4.2, "right"),
        "Baseline_Fixed_Reflexion": (0.35, 3.8, "left"),
        "Ref_Thinking_ZeroShot": (0.38, -2.5, "left"),
        "Evolved_full_seed42": (-0.35, 4.8, "right"),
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
        lbl, fc, ec, mk, ms, zo = METHOD_STYLE[mkey]
        x = e["avg_tokens"] / 1000.0
        y = e["overall_hidden_pass"] * 100.0
        lo, hi = wilson_ci(e["overall_passed_count"], e["n_tasks"])
        wcol = PALETTE["moss"] if mkey == "Ref_Thinking_ZeroShot" else fc
        ax_hrd.vlines(x, lo, hi, color=wcol, linewidth=1.25, alpha=0.55, zorder=zo - 1)
        ax_hrd.scatter([x], [y], facecolor=fc, edgecolor=ec, marker=mk, s=ms**2 * 1.55,
                       linewidths=0.95, zorder=zo)
        dx, dy, ha = hrd_offsets[mkey]
        fw = "bold" if mkey in ("Evolved_full_seed42", "Ref_Thinking_ZeroShot") else "normal"
        tc = fc if mkey == "Evolved_full_seed42" else PALETTE["charcoal"]
        ax_hrd.text(x + dx, y + dy, lbl, fontsize=7.8, fontweight=fw, color=tc,
                    ha=ha, va="center", zorder=zo + 2)

    ax_hrd.set_xlabel("单题平均词元数 (千)")
    ax_hrd.set_xlim(1.0, 12.2)

    # ---- Panel c: Regime-Shift Slopegraph (Zero Result Numbers!) ----
    style_axes(ax_slp, grid_axis="y")
    ax_slp.spines["left"].set_visible(False)
    ax_slp.tick_params(axis="y", length=0, labelleft=False)
    add_panel_label(ax_slp, "c", x=-0.06, y=1.03)

    ax_slp.axvline(0.0, color=PALETTE["fog_mid"], linewidth=1.0, zorder=1)
    ax_slp.axvline(1.0, color=PALETTE["fog_mid"], linewidth=1.0, zorder=1)

    right_label_y = {
        "Baseline_Fixed_Reflexion": 69.8,
        "Evolved_full_seed42": 64.0,
        "H0_Naive_ZeroShot": 58.2,
        "Baseline_BestOfN_6": 50.0,
        "Ref_Thinking_ZeroShot": 36.7,
    }

    for mkey in core_keys:
        lbl, fc, ec, mk, ms, zo = METHOD_STYLE[mkey]
        y0 = std[mkey]["overall_pass_rate"] * 100.0
        y1 = hrd[mkey]["overall_hidden_pass"] * 100.0
        lcol = PALETTE["moss"] if mkey == "Ref_Thinking_ZeroShot" else fc
        lw = 2.35 if mkey in ("Evolved_full_seed42", "Ref_Thinking_ZeroShot") else 1.75
        ls = "--" if mkey == "Ref_Thinking_ZeroShot" else "-"
        ax_slp.plot([0.0, 1.0], [y0, y1], color=lcol, linewidth=lw, linestyle=ls, zorder=zo)
        ax_slp.scatter([0.0, 1.0], [y0, y1], facecolor=fc, edgecolor=ec, marker=mk, s=38,
                       linewidths=0.9, zorder=zo + 1)

        fw = "bold" if mkey == "Evolved_full_seed42" else "normal"
        tc = fc if mkey == "Evolved_full_seed42" else PALETTE["charcoal"]
        ly1 = right_label_y[mkey]
        if abs(ly1 - y1) > 1.8:
            ax_slp.plot([1.03, 1.10], [y1, ly1], color=PALETTE["fog_mid"], linewidth=0.75, zorder=1)
        ax_slp.text(1.12, ly1, lbl, ha="left", va="center", fontsize=7.8, fontweight=fw, color=tc)

    ax_slp.set_xlim(-0.18, 1.98)
    ax_slp.set_xticks([0.0, 1.0])
    ax_slp.set_xticklabels(["标准套件", "高难度套件"], fontsize=8.8)
    ax_slp.set_xlabel("评估难度区间")

    save_figure(fig, "fig4_dual_difficulty_transfer")


# ===========================================================================
# Figure 5: Difficulty-Sorted Nature Oncoprint & Aligned Outcome Strip (v4)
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
    raw_tasks = [r["task_id"] for r in hrd[row_specs[0][0]]["raw"]["per_task"]]
    n_tasks = len(raw_tasks)

    # Precompute solve count and sort columns by consensus difficulty INSIDE Synthesis (0..14) & Debugging (15..29)
    def col_sort_key(ti: int):
        flags = [1 if hrd[mk]["raw"]["per_task"][ti]["passed_hidden"] else 0 for mk, _ in row_specs]
        tot = sum(flags)
        # Most solved on left -> unique wins cleanly grouped -> unsolved wall on right
        return (-tot, -flags[0], -flags[1], -flags[2], -flags[3], -flags[4], ti)

    synth_order = sorted(range(0, 15), key=col_sort_key)
    debug_order = sorted(range(15, 30), key=col_sort_key)
    col_order = synth_order + debug_order

    pass_counts = {
        ti: sum(1 for mk, _ in row_specs if hrd[mk]["raw"]["per_task"][ti]["passed_hidden"])
        for ti in range(n_tasks)
    }

    STATE_COLORS = {
        "unique_pass": PALETTE["terracotta"],
        "shared_pass": PALETTE["moss_mid"],
        "pub_only": PALETTE["sand"],
        "pub_fail": PALETTE["fog_light"],
        "empty_code": PALETTE["rose"],
    }

    fig = plt.figure(figsize=(13.4, 3.30))
    gs = GridSpec(1, 2, width_ratios=[2.55, 1.0], wspace=0.06)
    ax_mat = fig.add_subplot(gs[0, 0])
    ax_bar = fig.add_subplot(gs[0, 1], sharey=ax_mat)

    y_centers = np.arange(n_rows, dtype=float)
    cell_h = 0.64
    cell_w = 0.78
    gap_x = 0.70

    def x_pos(disp_i: int) -> float:
        return float(disp_i) + (gap_x if disp_i >= 15 else 0.0)

    div_x = 14.5 + gap_x / 2.0
    ax_mat.axvline(div_x, color=PALETTE["ref"], linestyle="--", linewidth=0.95, zorder=1)

    row_breakdowns = []
    for ri, (mkey, _) in enumerate(row_specs):
        per_t = hrd[mkey]["raw"]["per_task"]
        counts = {"unique_pass": 0, "shared_pass": 0, "pub_only": 0, "pub_fail": 0, "empty_code": 0}
        for disp_i, ti in enumerate(col_order):
            rec = per_t[ti]
            if rec["passed_hidden"]:
                st = "unique_pass" if pass_counts[ti] == 1 else "shared_pass"
            elif rec["hidden_error_type"] == "EmptyCode":
                st = "empty_code"
            elif rec["passed_public"]:
                st = "pub_only"
            else:
                st = "pub_fail"
            counts[st] += 1

            cx = x_pos(disp_i)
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
    ax_mat.set_ylim(n_rows - 0.35, -0.65)
    ax_mat.set_yticks(y_centers)
    ax_mat.set_yticklabels([lbl for _, lbl in row_specs], fontsize=8.8)
    for tick_lbl in ax_mat.get_yticklabels():
        if tick_lbl.get_text() == "EvoHarness s42":
            tick_lbl.set_fontweight("bold")
            tick_lbl.set_color(PALETTE["terracotta"])

    xticks = [x_pos(di) for di in range(n_tasks)]
    xtick_labels = [f"{col_order[di] + 1:02d}" for di in range(n_tasks)]
    ax_mat.set_xticks(xticks)
    ax_mat.set_xticklabels(xtick_labels, fontsize=7.0)
    ax_mat.set_xlabel("AlgoDebug-Hard 任务编号")
    for sp in ("top", "right", "left"):
        ax_mat.spines[sp].set_visible(False)
    ax_mat.tick_params(axis="y", length=0)

    ax_mat.text(x_pos(7), -0.82, "代码合成", ha="center", va="bottom", fontsize=8.5, color=PALETTE["charcoal"])
    ax_mat.text(x_pos(22), -0.82, "多缺陷调试", ha="center", va="bottom", fontsize=8.5, color=PALETTE["charcoal"])
    add_panel_label(ax_mat, "a", x=-0.12, y=1.06)

    # ---- Panel b: Row-Aligned Outcome Composition (ZERO inline result numbers!) ----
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
                left += val

    ax_bar.set_xlim(0, 31.0)
    ax_bar.set_xticks([0, 10, 20, 30])
    ax_bar.set_xlabel("任务数")

    legend_handles = [
        Patch(facecolor=STATE_COLORS["unique_pass"], edgecolor=PALETTE["terracotta_dark"], label="独占通过"),
        Patch(facecolor=STATE_COLORS["shared_pass"], edgecolor=PALETTE["white"], label="共同通过"),
        Patch(facecolor=STATE_COLORS["pub_only"], edgecolor=PALETTE["white"], label="公开通过但隐藏失败"),
        Patch(facecolor=STATE_COLORS["pub_fail"], edgecolor=PALETTE["fog_dark"], label="公开测试失败"),
        Patch(facecolor=STATE_COLORS["empty_code"], edgecolor=PALETTE["white"], label="空代码截断"),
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
    print("Rendered v4 Fig 4 & Fig 5 cleanly!")
