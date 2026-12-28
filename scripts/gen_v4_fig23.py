"""Render Nature-grade v4 preview Figures 2 & 3 (PDF + 300 DPI PNG).

Strict compliance with user's 5-point Nature standard:
- ZERO result numbers inside any plot (no curve endpoint percentages, no node percentages, no bar counts).
- ZERO internal subplot/panel titles (lowercase bold a, b, c only).
- Nature sentence-case axis labels, unified low-saturation oil-painting palette, #FFFFFF canvas, Arial font.
- Fig 2: True unjittered coordinates with concentric hollow/solid marker layering, neutral warm-linen Panel c shading.
- Fig 3: True aspect='equal' circular lineage nodes colored by sequential oil-painting pass-rate ramp + mini colorbar
         (only node IDs n0-n12 inside); Panel b plots non-truncated LOC trajectories cleanly without 0-LOC sawtooth spikes;
         Panel c displays clean proportional gate-rejection causes without inline fraction clutter.

Saves strictly to e:\\sdxx\\report\\figures\\previews\\v4\\ (preserving v1/v2/v3 history).
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, List

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap, Normalize
from matplotlib.gridspec import GridSpec
from matplotlib.lines import Line2D
from matplotlib.patches import Circle, FancyArrowPatch, Patch, Rectangle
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
    "linen": "#F6F3ED",
    "white": "#FFFFFF",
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


def style_axes(ax: plt.Axes, grid_axis: str = "y") -> None:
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


def save_figure(fig: plt.Figure, stem: str) -> None:
    fig.savefig(OUT_DIR / f"{stem}.pdf", bbox_inches="tight", pad_inches=0.07)
    fig.savefig(OUT_DIR / f"{stem}.png", dpi=300, bbox_inches="tight", pad_inches=0.07)
    fig.savefig(ART_DIR / f"{stem}.png", dpi=300, bbox_inches="tight", pad_inches=0.07)
    plt.close(fig)


# ===========================================================================
# Figure 2: Multi-Generation Evolution Dynamics & Causal Intervention (v4)
# ===========================================================================
def plot_fig2() -> None:
    # Exact unjittered real values; concentric hollow/filled marker hierarchy resolves ties cleanly
    specs = [
        # (run_name, label, color, ls, marker, lw, ms, hollow, zorder)
        ("full_seed42", "EvoHarness s42", PALETTE["terracotta"], "-", "o", 2.35, 5.5, False, 7),
        ("full_seed123", "EvoHarness s123", PALETTE["terracotta_light"], "--", "s", 1.75, 6.4, True, 4),
        ("full_relaxed_seed123", "Relaxed s123", PALETTE["terracotta_dark"], ":", "P", 1.95, 4.7, False, 6),
        ("no_archive_seed42", "No Archive", PALETTE["sand"], "-.", "^", 1.75, 5.1, False, 3),
        ("no_penalty_seed42", "No Penalty", PALETTE["olive"], "--", "v", 1.75, 6.1, True, 4),
        ("no_trace_seed42", "No Trace", PALETTE["rose"], ":", "D", 1.95, 4.3, False, 5),
    ]

    histories = {r: load_json(RUNS_DIR / r / "history.json") for r, *_ in specs}
    g0_evo = [histories[r][0]["best_evo_pass"] * 100.0 for r, *_ in specs]
    g0_val = [float(histories[r][0]["best_val_pass_overall"]) * 100.0 for r, *_ in specs]
    evo_m, evo_s = float(np.mean(g0_evo)), float(np.std(g0_evo, ddof=1))
    val_m, val_s = float(np.mean(g0_val)), float(np.std(g0_val, ddof=1))

    fig, axes = plt.subplots(1, 3, figsize=(13.2, 3.55))
    for ax in axes:
        style_axes(ax, grid_axis="y")

    # Gen-0 reference bands (Panels a & b) and neutral overfitting zone (Panel c)
    axes[0].axhspan(evo_m - evo_s, evo_m + evo_s, color=PALETTE["fog_light"], alpha=0.55, zorder=0)
    axes[0].axhline(evo_m, color=PALETTE["ref"], linestyle="--", linewidth=0.95, zorder=1)
    axes[1].axhspan(val_m - val_s, val_m + val_s, color=PALETTE["fog_light"], alpha=0.55, zorder=0)
    axes[1].axhline(val_m, color=PALETTE["ref"], linestyle="--", linewidth=0.95, zorder=1)
    axes[2].axhspan(0, 36, color=PALETTE["linen"], alpha=0.80, zorder=0)
    axes[2].axhline(0, color=PALETTE["ref"], linestyle="--", linewidth=1.0, zorder=1)

    for rname, label, color, ls, mk, lw, ms, hollow, zo in specs:
        h = histories[rname]
        gens = [row["generation"] for row in h]
        evo = [row["best_evo_pass"] * 100.0 for row in h]
        val_sel = [float(row["best_node_evo_val_pass"]) * 100.0 for row in h]
        gap = [row["gen_gap_evo_minus_val"] * 100.0 for row in h]

        mfc = PALETTE["white"] if hollow else color
        kw = dict(
            color=color, linestyle=ls, marker=mk, linewidth=lw, markersize=ms,
            markerfacecolor=mfc, markeredgecolor=color, markeredgewidth=1.35, zorder=zo,
        )
        axes[0].plot(gens, evo, label=label, **kw)
        axes[1].plot(gens, val_sel, **kw)
        axes[2].plot(gens, gap, **kw)

    ylabels = ["演化集通过率 (%)", "验证集通过率 (%)", "泛化落差 (百分点)"]
    ylims = [(68, 104), (45, 92), (-12, 35)]
    yticks_list = [[70, 80, 90, 100], [50, 60, 70, 80, 90], [-10, 0, 10, 20, 30]]
    for idx, (ax, yl, ylim, yt) in enumerate(zip(axes, ylabels, ylims, yticks_list)):
        ax.set_xlabel("演化代数")
        ax.set_ylabel(yl)
        ax.set_xlim(-0.30, 6.35)
        ax.set_xticks(range(7))
        ax.set_ylim(*ylim)
        ax.set_yticks(yt)
        add_panel_label(ax, chr(ord("a") + idx))

    handles, labels = axes[0].get_legend_handles_labels()
    handles.append(Patch(facecolor=PALETTE["fog_light"], edgecolor=PALETTE["ref"], linestyle="--", label="初始基线带"))
    labels.append("初始基线带")
    fig.legend(
        handles, labels,
        loc="upper center",
        bbox_to_anchor=(0.5, 1.07),
        ncol=7,
        columnspacing=1.2,
        handletextpad=0.45,
        handlelength=1.9,
    )
    plt.subplots_adjust(wspace=0.28)
    save_figure(fig, "fig2_evolution_dynamics")


# ===========================================================================
# Figure 3: True-Circle Lineage, Clean Bloat Trajectory & Gate Anatomy (v4)
# ===========================================================================
def _classify_rejection(violations: List[str]) -> str:
    joined = " ".join(violations).lower()
    if "getattr" in joined or "_max_tokens" in joined or "disallowed" in joined or "forbidden" in joined:
        return "security"
    if "exceeds hard cap" in joined or "loc" in joined:
        return "loc_cap"
    return "truncated"


def plot_fig3() -> None:
    fig = plt.figure(figsize=(13.6, 4.75))
    gs = GridSpec(2, 2, width_ratios=[1.26, 1.0], height_ratios=[1.12, 0.88], wspace=0.25, hspace=0.46)
    ax_tree = fig.add_subplot(gs[:, 0])
    ax_loc = fig.add_subplot(gs[0, 1])
    ax_gate = fig.add_subplot(gs[1, 1])

    # ---- Panel a: True-Circle Branching Genealogy (full_seed42) ----
    arch = load_json(RUNS_DIR / "full_seed42" / "archive.json")
    nodes = arch["nodes"]
    order = arch["order"]

    best_path = set()
    cur = "node_10"
    while cur:
        best_path.add(cur)
        cur = nodes[cur]["parent_id"]

    # Equal-aspect coordinate grid: x = generation 0..6, y in [0, 3.8]
    pos = {
        "node_00": (0.0, 1.95),
        "node_01": (1.0, 3.15),
        "node_02": (1.0, 1.10),
        "node_03": (2.0, 1.70),
        "node_04": (2.0, 0.45),
        "node_05": (3.0, 3.15),
        "node_06": (3.0, 1.15),
        "node_07": (4.0, 2.55),
        "node_08": (4.0, 0.95),
        "node_09": (5.0, 2.98),
        "node_10": (5.0, 1.85),
        "node_11": (6.0, 2.85),
        "node_12": (6.0, 1.10),
    }

    # Sequential low-saturation terracotta colormap for node D_evo pass rate (65% -> 100%)
    cmap = LinearSegmentedColormap.from_list(
        "oil_terracotta",
        ["#E8ECF2", "#EAD9CE", "#DF9B80", "#C46542", "#863B20"],
    )
    norm = Normalize(vmin=65.0, vmax=100.0)

    ax_tree.set_aspect("equal")
    ax_tree.set_xlim(-0.60, 6.60)
    ax_tree.set_ylim(-0.15, 4.15)
    style_axes(ax_tree, grid_axis="x")
    ax_tree.spines["left"].set_visible(False)
    ax_tree.set_yticks([])
    ax_tree.set_xticks(range(7))
    ax_tree.set_xlabel("演化代数")
    add_panel_label(ax_tree, "a", x=-0.04, y=1.02)

    radius = 0.31
    for nid in order:
        nd = nodes[nid]
        pid = nd["parent_id"]
        if not pid:
            continue
        x1, y1 = pos[pid]
        x2, y2 = pos[nid]
        on_best = (pid in best_path and nid in best_path)
        same_gen = (abs(x2 - x1) < 1e-6)
        ang = math.atan2(y2 - y1, x2 - x1)
        sx, sy = x1 + radius * math.cos(ang), y1 + radius * math.sin(ang)
        ex, ey = x2 - radius * math.cos(ang), y2 - radius * math.sin(ang)

        rad = 0.28 if same_gen else (0.12 if abs(x2 - x1) > 1.5 else 0.05)
        is_noop = (pid == "node_07" and nid == "node_10")
        arrow = FancyArrowPatch(
            (sx, sy), (ex, ey),
            connectionstyle=f"arc3,rad={rad}",
            arrowstyle="-|>,head_length=4.6,head_width=2.5",
            linewidth=2.15 if on_best else 1.0,
            linestyle="--" if is_noop else "-",
            color=PALETTE["terracotta_dark"] if on_best else PALETTE["fog_dark"],
            zorder=3 if on_best else 2,
        )
        ax_tree.add_patch(arrow)

    for nid in order:
        nd = nodes[nid]
        x, y = pos[nid]
        pct = nd["pass_rate_evo"] * 100.0
        on_best = nid in best_path
        accepted = (nd["status"] == "accepted")
        fc = cmap(norm(pct))
        if on_best:
            ec, lw = PALETTE["terracotta_dark"], 2.0
        elif accepted:
            ec, lw = PALETTE["moss"], 1.55
        else:
            ec, lw = PALETTE["fog_dark"], 0.95
        tc = PALETTE["white"] if pct >= 93.0 else PALETTE["charcoal"]

        circ = Circle((x, y), radius=radius, facecolor=fc, edgecolor=ec, linewidth=lw, zorder=4)
        ax_tree.add_patch(circ)
        short = f"n{int(nid.split('_')[1])}"
        ax_tree.text(x, y, short, ha="center", va="center", fontsize=8.0, fontweight="bold", color=tc, zorder=5)

    # Pure-vector PDF-safe horizontal mini colorbar using native ax.inset_axes (zero PDF transform bug!)
    cax = ax_tree.inset_axes([0.64, 0.915, 0.33, 0.042])
    n_bins = 120
    xs_cb = np.linspace(65.0, 100.0, n_bins + 1)
    for k in range(n_bins):
        mid = 0.5 * (xs_cb[k] + xs_cb[k + 1])
        cax.add_patch(Rectangle((xs_cb[k], 0.0), xs_cb[k + 1] - xs_cb[k] + 0.08, 1.0,
                                facecolor=cmap(norm(mid)), edgecolor="none"))
    cax.set_xlim(65.0, 100.0)
    cax.set_ylim(0.0, 1.0)
    cax.set_yticks([])
    cax.set_xticks([70, 85, 100])
    cax.tick_params(axis="x", labelsize=7.0, length=2.5, width=0.7, pad=1.5, direction="out")
    for sp in cax.spines.values():
        sp.set_linewidth(0.65)
        sp.set_color(PALETTE["charcoal"])
    cax.set_xlabel("演化通过率 (%)", fontsize=7.4, labelpad=2.5, color=PALETTE["charcoal"])

    # Compact edge/ring legend top-left of Panel a
    tree_handles = [
        Line2D([0], [0], color=PALETTE["terracotta_dark"], linewidth=2.0, label="胜出谱系"),
        Line2D([0], [0], color=PALETTE["terracotta_dark"], linewidth=1.7, linestyle="--", label="空操作步"),
        Line2D([0], [0], marker="o", color="none", markerfacecolor=PALETTE["white"],
               markeredgecolor=PALETTE["moss"], markeredgewidth=1.5, markersize=6.2, label="接纳分支"),
    ]
    ax_tree.legend(handles=tree_handles, loc="upper left", bbox_to_anchor=(-0.01, 1.02),
                   ncol=2, columnspacing=0.9, handletextpad=0.4, fontsize=7.4)

    # ---- Panel b: Non-Truncated Candidate LOC Trajectories (No 0-LOC Sawtooth!) ----
    style_axes(ax_loc, grid_axis="y")
    add_panel_label(ax_loc, "b", x=-0.16, y=1.06)

    loc_runs = [
        ("full_seed42", "EvoHarness s42", PALETTE["terracotta"], "-", "o", 2.15, 4.4, 6),
        ("no_penalty_seed42", "No Penalty", PALETTE["olive"], "--", "v", 1.9, 4.8, 4),
        ("no_archive_seed42", "No Archive", PALETTE["sand"], "-.", "^", 1.7, 4.4, 3),
        ("full_relaxed_seed123", "Relaxed s123", PALETTE["terracotta_dark"], ":", "P", 1.85, 4.6, 5),
    ]

    ax_loc.axhline(450, color=PALETTE["terracotta_dark"], linestyle="--", linewidth=0.95, zorder=1)

    for rname, label, color, ls, mk, lw, ms, zo in loc_runs:
        a = load_json(RUNS_DIR / rname / "archive.json")
        # Keep ONLY non-truncated candidates (loc > 0) so truncated missing-code rejects don't create false 0-LOC spikes!
        xs_line, ys_line = [], []
        xs_ok, ys_ok = [], []
        xs_rej, ys_rej = [], []
        for idx, nid in enumerate(a["order"]):
            nd = a["nodes"][nid]
            loc = nd["loc"]
            if loc <= 0:
                continue
            xs_line.append(idx)
            ys_line.append(loc)
            if nd["status"] == "rejected_gate":
                xs_rej.append(idx)
                ys_rej.append(loc)
            else:
                xs_ok.append(idx)
                ys_ok.append(loc)
        ax_loc.plot(xs_line, ys_line, color=color, linestyle=ls, linewidth=lw, alpha=0.90, label=label, zorder=zo)
        ax_loc.scatter(xs_ok, ys_ok, color=color, marker=mk, s=ms**2, zorder=zo + 1)
        if xs_rej:
            ax_loc.scatter(xs_rej, ys_rej, color=PALETTE["terracotta_dark"], marker="x", s=38, linewidths=1.45, zorder=zo + 2)

    ax_loc.set_xlabel("候选节点序号")
    ax_loc.set_ylabel("有效代码行数")
    ax_loc.set_xlim(-0.4, 12.6)
    ax_loc.set_xticks([0, 2, 4, 6, 8, 10, 12])
    ax_loc.set_ylim(30, 515)
    ax_loc.set_yticks([100, 200, 300, 400, 450])
    # Subtle highlight on the 450 y-tick label to denote the hard cap without inline text clutter
    for tlbl in ax_loc.get_yticklabels():
        if tlbl.get_text() == "450":
            tlbl.set_color(PALETTE["terracotta_dark"])
            tlbl.set_fontweight("bold")

    h_loc, l_loc = ax_loc.get_legend_handles_labels()
    h_loc.append(Line2D([0], [0], marker="x", color="none", markeredgecolor=PALETTE["terracotta_dark"],
                        markersize=5.6, markeredgewidth=1.4, label="门控拦截"))
    l_loc.append("门控拦截")
    ax_loc.legend(h_loc, l_loc, loc="lower center", bbox_to_anchor=(0.48, 1.03),
                  ncol=3, fontsize=7.3, columnspacing=0.85, handletextpad=0.35, handlelength=1.55)

    # ---- Panel c: Static Safety-Gate Rejection Anatomy (Zero Inline Counts) ----
    style_axes(ax_gate, grid_axis="x")
    add_panel_label(ax_gate, "c", x=-0.16, y=1.06)

    gate_runs = [
        ("no_penalty_seed42", "No Penalty"),
        ("full_relaxed_seed123", "Relaxed s123"),
        ("no_archive_seed42", "No Archive"),
        ("full_seed123", "EvoHarness s123"),
        ("no_trace_seed42", "No Trace"),
        ("full_seed42", "EvoHarness s42"),
    ]
    cats = [
        ("security", "AST 安全违规", PALETTE["rose"]),
        ("loc_cap", "LOC 超限", PALETTE["olive"]),
        ("truncated", "输出截断", PALETTE["fog_dark"]),
    ]

    ys = np.arange(len(gate_runs))
    for row_i, (rname, _) in enumerate(gate_runs):
        a = load_json(RUNS_DIR / rname / "archive.json")
        cands = [a["nodes"][k] for k in a["order"] if a["nodes"][k]["generation"] >= 1]
        n_tot = len(cands)
        counts = {"security": 0, "loc_cap": 0, "truncated": 0}
        for nd in cands:
            if nd["status"] == "rejected_gate":
                counts[_classify_rejection(nd["gate_violations"])] += 1
        left = 0.0
        for ckey, _, ccol in cats:
            pct = 100.0 * counts[ckey] / max(1, n_tot)
            if pct > 0:
                ax_gate.barh(row_i, pct, left=left, height=0.56, color=ccol,
                             edgecolor=PALETTE["white"], linewidth=0.75, zorder=3)
                left += pct

    ax_gate.set_yticks(ys)
    ax_gate.set_yticklabels([lbl for _, lbl in gate_runs], fontsize=8.1)
    ax_gate.set_ylim(len(gate_runs) - 0.35, -0.65)
    ax_gate.set_xlim(0, 68)
    ax_gate.set_xticks([0, 20, 40, 60])
    ax_gate.set_xlabel("门控拦截率 (%)")
    gate_handles = [Patch(facecolor=ccol, label=clbl) for _, clbl, ccol in cats]
    ax_gate.legend(handles=gate_handles, loc="lower right", ncol=1, fontsize=7.5,
                   handlelength=1.15, handletextpad=0.45)

    save_figure(fig, "fig3_bloat_and_genealogy")


if __name__ == "__main__":
    plot_fig2()
    plot_fig3()
    print("Rendered v4 Fig 2 & Fig 3 cleanly!")
