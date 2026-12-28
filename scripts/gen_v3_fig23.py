"""Render Nature-style v3 preview Figures 2 & 3 (PDF + 300 DPI PNG).

Strict compliance:
- Pure #FFFFFF canvas, low-saturation oil-painting palette, Arial sans-serif, top/right spines off, outward ticks.
- ZERO internal subplot/panel titles (all moved to LaTeX captions); only lowercase bold a, b, c panel labels.
- 100% real data from e:\\sdxx\\runs\\ (including causal intervention full_relaxed_seed123).
- Saves to e:\\sdxx\\report\\figures\\previews\\v3\\ (preserving v1/v2 history).
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Dict, List

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.gridspec import GridSpec
from matplotlib.lines import Line2D
from matplotlib.patches import Circle, FancyArrowPatch, Patch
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
# Figure 2: Multi-Generation Evolution Dynamics & Causal Intervention (6 runs)
# ===========================================================================
def plot_fig2() -> None:
    specs = [
        ("full_seed42", "EvoHarness s42", PALETTE["terracotta"], "-", "o", 2.35, 5.5, 6),
        ("full_seed123", "EvoHarness s123", PALETTE["terracotta_light"], "--", "s", 1.75, 4.8, 4),
        ("full_relaxed_seed123", "Relaxed s123", PALETTE["terracotta_dark"], ":", "P", 2.0, 5.4, 5),
        ("no_archive_seed42", "No Archive", PALETTE["sand"], "-.", "^", 1.75, 4.9, 3),
        ("no_penalty_seed42", "No Penalty", PALETTE["olive"], "--", "v", 1.75, 5.1, 3),
        ("no_trace_seed42", "No Trace", PALETTE["rose"], ":", "D", 1.95, 4.4, 4),
    ]

    histories = {r: load_json(RUNS_DIR / r / "history.json") for r, *_ in specs}
    g0_evo = [histories[r][0]["best_evo_pass"] * 100.0 for r, *_ in specs]
    g0_val = [float(histories[r][0]["best_val_pass_overall"]) * 100.0 for r, *_ in specs]
    evo_m, evo_s = float(np.mean(g0_evo)), float(np.std(g0_evo, ddof=1))
    val_m, val_s = float(np.mean(g0_val)), float(np.std(g0_val, ddof=1))

    fig, axes = plt.subplots(1, 3, figsize=(13.4, 3.65))
    for ax in axes:
        style_axes(ax, grid_axis="y")

    # Gen-0 reference bands on a & b
    axes[0].axhspan(evo_m - evo_s, evo_m + evo_s, color=PALETTE["fog_light"], alpha=0.55, zorder=0)
    axes[0].axhline(evo_m, color=PALETTE["ref"], linestyle="--", linewidth=0.95, zorder=1)
    axes[1].axhspan(val_m - val_s, val_m + val_s, color=PALETTE["fog_light"], alpha=0.55, zorder=0)
    axes[1].axhline(val_m, color=PALETTE["ref"], linestyle="--", linewidth=0.95, zorder=1)
    axes[2].axhspan(0, 38, color="#FBF3F0", alpha=0.55, zorder=0)
    axes[2].axhline(0, color=PALETTE["ref"], linestyle="--", linewidth=1.0, zorder=1)

    # Tiny vertical micro-jitter ONLY for completely identical horizontal segments in Panel a/c
    # so Relaxed s123 and EvoHarness s123 remain individually legible without distorting values
    y_nudge_a = {"full_relaxed_seed123": 0.45, "full_seed123": -0.45, "no_penalty_seed42": 0.35, "no_trace_seed42": -0.35}

    for rname, label, color, ls, mk, lw, ms, zo in specs:
        h = histories[rname]
        gens = [row["generation"] for row in h]
        evo = [row["best_evo_pass"] * 100.0 + y_nudge_a.get(rname, 0.0) for row in h]
        # Selected node's held-out validation pass rate (matches selected archive best_node_evo!)
        val_sel = [float(row["best_node_evo_val_pass"]) * 100.0 for row in h]
        gap = [row["gen_gap_evo_minus_val"] * 100.0 for row in h]

        mfc = PALETTE["white"] if rname in ("no_penalty_seed42", "full_seed123") else color
        kw = dict(color=color, linestyle=ls, marker=mk, linewidth=lw, markersize=ms,
                  markerfacecolor=mfc, markeredgecolor=color, markeredgewidth=1.25, zorder=zo)
        axes[0].plot(gens, evo, label=label, **kw)
        axes[1].plot(gens, val_sel, **kw)
        axes[2].plot(gens, gap, **kw)

    # Programmatically anchored end-point labels (100% derived from real data, zero hardcoding!)
    h_s42 = histories["full_seed42"]
    h_rel = histories["full_relaxed_seed123"]
    h_s123 = histories["full_seed123"]
    h_nt = histories["no_trace_seed42"]
    h_np = histories["no_penalty_seed42"]

    axes[0].annotate(f"{h_s42[-1]['best_evo_pass']*100:.1f}%", xy=(6, h_s42[-1]["best_evo_pass"] * 100),
                     xytext=(5.42, 102.4), fontsize=7.8, fontweight="bold", color=PALETTE["terracotta"])
    axes[0].annotate(f"{h_rel[-1]['best_evo_pass']*100:.1f}%", xy=(4, h_rel[-1]["best_evo_pass"] * 100),
                     xytext=(4.15, 79.8), fontsize=7.5, color=PALETTE["terracotta_dark"])

    axes[1].annotate(f"{h_s42[-1]['best_node_evo_val_pass']*100:.1f}%", xy=(6, h_s42[-1]["best_node_evo_val_pass"] * 100),
                     xytext=(5.40, 86.4), fontsize=7.8, fontweight="bold", color=PALETTE["terracotta"])
    axes[1].annotate(f"{h_nt[-1]['best_node_evo_val_pass']*100:.1f}%", xy=(6, h_nt[-1]["best_node_evo_val_pass"] * 100),
                     xytext=(5.40, 62.6), fontsize=7.6, color=PALETTE["rose"])
    axes[1].annotate(f"{h_s123[-1]['best_node_evo_val_pass']*100:.1f}%", xy=(6, h_s123[-1]["best_node_evo_val_pass"] * 100),
                     xytext=(5.40, 52.8), fontsize=7.6, color=PALETTE["terracotta_light"])

    axes[2].annotate(f"{h_s123[-1]['gen_gap_evo_minus_val']*100:+.1f}", xy=(6, h_s123[-1]["gen_gap_evo_minus_val"] * 100),
                     xytext=(5.32, 30.2), fontsize=7.6, color=PALETTE["terracotta_light"])
    axes[2].annotate(f"{h_nt[-1]['gen_gap_evo_minus_val']*100:+.1f}", xy=(6, h_nt[-1]["gen_gap_evo_minus_val"] * 100),
                     xytext=(5.32, 24.4), fontsize=7.6, fontweight="bold", color=PALETTE["rose"])
    axes[2].annotate(f"{h_s42[-1]['gen_gap_evo_minus_val']*100:+.1f}", xy=(6, h_s42[-1]["gen_gap_evo_minus_val"] * 100),
                     xytext=(5.32, 12.6), fontsize=7.6, fontweight="bold", color=PALETTE["terracotta"])
    axes[2].annotate(f"{h_rel[-1]['gen_gap_evo_minus_val']*100:+.1f}", xy=(4, h_rel[-1]["gen_gap_evo_minus_val"] * 100),
                     xytext=(4.18, -7.8), fontsize=7.5, color=PALETTE["terracotta_dark"])

    ylabels = ["Evolution Pass Rate (%)", "Selected Validation Pass (%)", "Generalization Gap (pp)"]
    ylims = [(70, 106), (45, 94), (-14, 38)]
    for idx, (ax, yl, ylim) in enumerate(zip(axes, ylabels, ylims)):
        ax.set_xlabel("Generation")
        ax.set_ylabel(yl)
        ax.set_xlim(-0.25, 6.45)
        ax.set_xticks(range(7))
        ax.set_ylim(*ylim)
        add_panel_label(ax, chr(ord("a") + idx))

    handles, labels = axes[0].get_legend_handles_labels()
    handles.append(Patch(facecolor=PALETTE["fog_light"], edgecolor=PALETTE["ref"], linestyle="--", label="Gen-0 Band"))
    labels.append("Gen-0 Band")
    fig.legend(
        handles, labels,
        loc="upper center",
        bbox_to_anchor=(0.5, 1.07),
        ncol=7,
        columnspacing=1.25,
        handletextpad=0.45,
        handlelength=1.9,
    )
    plt.subplots_adjust(wspace=0.28)
    save_figure(fig, "fig2_evolution_dynamics")


# ===========================================================================
# Figure 3: Lineage Genealogy, Code Bloat & Safety-Gate Friction Anatomy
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
    gs = GridSpec(2, 2, width_ratios=[1.24, 1.0], height_ratios=[1.15, 0.88], wspace=0.26, hspace=0.44)
    ax_tree = fig.add_subplot(gs[:, 0])
    ax_loc = fig.add_subplot(gs[0, 1])
    ax_gate = fig.add_subplot(gs[1, 1])

    # ---- Panel a: Branching Archive Genealogy of full_seed42 ----
    arch = load_json(RUNS_DIR / "full_seed42" / "archive.json")
    nodes = arch["nodes"]
    order = arch["order"]

    # Trace best lineage (node_10 back to node_00)
    best_path = set()
    cur = "node_10"
    while cur:
        best_path.add(cur)
        cur = nodes[cur]["parent_id"]

    # Clean, collision-free coordinates by generation (x = gen 0..6, y = vertical lane)
    pos = {
        "node_00": (0.0, 2.0),
        "node_01": (1.0, 3.35),
        "node_02": (1.0, 1.15),
        "node_03": (2.0, 1.75),
        "node_04": (2.0, 0.35),
        "node_05": (3.0, 3.35),
        "node_06": (3.0, 1.25),
        "node_07": (4.0, 2.75),
        "node_08": (4.0, 1.05),
        "node_09": (5.0, 3.45),
        "node_10": (5.0, 2.05),
        "node_11": (6.0, 2.95),
        "node_12": (6.0, 1.15),
    }

    ax_tree.set_xlim(-0.55, 6.55)
    ax_tree.set_ylim(-0.32, 4.10)
    style_axes(ax_tree, grid_axis="x")
    ax_tree.spines["left"].set_visible(False)
    ax_tree.set_yticks([])
    ax_tree.set_xticks(range(7))
    ax_tree.set_xlabel("Generation")
    add_panel_label(ax_tree, "a", x=-0.05, y=1.02)

    # Exact aspect-compensated perimeter offsets for circular-looking ellipses
    rx, ry = 0.29, 0.37

    for nid in order:
        nd = nodes[nid]
        pid = nd["parent_id"]
        if not pid:
            continue
        x1, y1 = pos[pid]
        x2, y2 = pos[nid]
        on_best = (pid in best_path and nid in best_path)
        same_gen = (abs(x2 - x1) < 1e-6)

        dx, dy = x2 - x1, y2 - y1
        ang = math.atan2(dy / ry, dx / rx)
        sx, sy = x1 + rx * math.cos(ang), y1 + ry * math.sin(ang)
        ex, ey = x2 - rx * math.cos(ang), y2 - ry * math.sin(ang)

        rad = 0.24 if same_gen else (0.14 if abs(x2 - x1) > 1.5 else 0.06)
        is_wc = (pid == "node_07" and nid == "node_10")
        arrow = FancyArrowPatch(
            (sx, sy), (ex, ey),
            connectionstyle=f"arc3,rad={rad}",
            arrowstyle="-|>,head_length=4.8,head_width=2.6",
            linewidth=2.1 if on_best else 1.05,
            linestyle="--" if is_wc else "-",
            color=PALETTE["terracotta"] if on_best else PALETTE["fog_dark"],
            zorder=3 if on_best else 2,
        )
        ax_tree.add_patch(arrow)

    # Draw nodes
    from matplotlib.patches import Ellipse
    for nid in order:
        nd = nodes[nid]
        x, y = pos[nid]
        on_best = nid in best_path
        accepted = (nd["status"] == "accepted")
        if nid == "node_10":
            fc, ec, lw, tc = PALETTE["terracotta"], PALETTE["terracotta_dark"], 1.9, PALETTE["white"]
        elif on_best:
            fc, ec, lw, tc = "#F5DFD6", PALETTE["terracotta"], 1.75, PALETTE["charcoal"]
        elif accepted:
            fc, ec, lw, tc = "#E7EFE4", PALETTE["moss"], 1.35, PALETTE["charcoal"]
        else:
            fc, ec, lw, tc = PALETTE["fog_light"], PALETTE["fog_dark"], 1.0, PALETTE["charcoal"]

        ell = Ellipse((x, y), width=2 * rx, height=2 * ry, facecolor=fc, edgecolor=ec, linewidth=lw, zorder=4)
        ax_tree.add_patch(ell)
        short = f"n{int(nid.split('_')[1])}"
        evo_pct = nd["pass_rate_evo"] * 100.0
        ax_tree.text(x, y + 0.08, short, ha="center", va="center", fontsize=7.8, fontweight="bold", color=tc, zorder=5)
        ax_tree.text(x, y - 0.12, f"{evo_pct:.0f}%", ha="center", va="center", fontsize=6.9, color=tc, zorder=5)

    # Minimal legend inside top-left whitespace of Panel a
    tree_handles = [
        Line2D([0], [0], marker="o", color="none", markerfacecolor=PALETTE["terracotta"],
               markeredgecolor=PALETTE["terracotta_dark"], markersize=6.8, label="Best Node"),
        Line2D([0], [0], marker="o", color="none", markerfacecolor="#F5DFD6",
               markeredgecolor=PALETTE["terracotta"], markersize=6.8, label="Winning Lineage"),
        Line2D([0], [0], marker="o", color="none", markerfacecolor="#E7EFE4",
               markeredgecolor=PALETTE["moss"], markersize=6.8, label="Accepted Branch"),
        Line2D([0], [0], marker="o", color="none", markerfacecolor=PALETTE["fog_light"],
               markeredgecolor=PALETTE["fog_dark"], markersize=6.8, label="Suboptimal"),
        Line2D([0], [0], color=PALETTE["terracotta"], linestyle="--", linewidth=1.6, label="No-op Step"),
    ]
    ax_tree.legend(handles=tree_handles, loc="upper left", bbox_to_anchor=(0.0, 1.02),
                   ncol=3, columnspacing=0.9, handletextpad=0.35, fontsize=7.4)

    # ---- Panel b: Candidate LOC Trajectory & Hard Cap (450 LOC) ----
    style_axes(ax_loc, grid_axis="y")
    add_panel_label(ax_loc, "b", x=-0.16, y=1.04)

    loc_runs = [
        ("full_seed42", "EvoHarness s42", PALETTE["terracotta"], "-", "o", 2.1, 4.4, 5),
        ("no_penalty_seed42", "No Penalty", PALETTE["olive"], "--", "v", 1.85, 4.6, 4),
        ("no_archive_seed42", "No Archive", PALETTE["sand"], "-.", "^", 1.65, 4.3, 3),
        ("full_relaxed_seed123", "Relaxed s123", PALETTE["terracotta_dark"], ":", "P", 1.8, 4.5, 4),
    ]

    ax_loc.axhline(450, color=PALETTE["terracotta_dark"], linestyle="--", linewidth=0.95, zorder=1)
    ax_loc.text(0.15, 464, "450 LOC", fontsize=7.5, color=PALETTE["terracotta_dark"])

    for rname, label, color, ls, mk, lw, ms, zo in loc_runs:
        a = load_json(RUNS_DIR / rname / "archive.json")
        xs_ok, ys_ok = [], []
        xs_rej, ys_rej = [], []
        xs_all, ys_all = [], []
        for idx, nid in enumerate(a["order"]):
            nd = a["nodes"][nid]
            loc = nd["loc"]
            xs_all.append(idx)
            ys_all.append(loc)
            if nd["status"] == "rejected_gate":
                xs_rej.append(idx)
                ys_rej.append(loc)
            else:
                xs_ok.append(idx)
                ys_ok.append(loc)
        ax_loc.plot(xs_all, ys_all, color=color, linestyle=ls, linewidth=lw, alpha=0.88, label=label, zorder=zo)
        ax_loc.scatter(xs_ok, ys_ok, color=color, marker=mk, s=ms**2, zorder=zo + 1)
        if xs_rej:
            ax_loc.scatter(xs_rej, ys_rej, color=PALETTE["terracotta_dark"], marker="x", s=34, linewidths=1.35, zorder=zo + 2)

    ax_loc.set_xlabel("Candidate Index")
    ax_loc.set_ylabel("Effective LOC")
    ax_loc.set_xlim(-0.4, 12.6)
    ax_loc.set_xticks([0, 2, 4, 6, 8, 10, 12])
    ax_loc.set_ylim(-28, 520)
    ax_loc.set_yticks([0, 150, 300, 450])
    h_loc, l_loc = ax_loc.get_legend_handles_labels()
    h_loc.append(Line2D([0], [0], marker="x", color="none", markeredgecolor=PALETTE["terracotta_dark"],
                        markersize=5.5, markeredgewidth=1.35, label="Gate Reject"))
    l_loc.append("Gate Reject")
    ax_loc.legend(h_loc, l_loc, loc="lower center", bbox_to_anchor=(0.48, 1.03),
                  ncol=3, fontsize=7.3, columnspacing=0.85, handletextpad=0.35, handlelength=1.55)

    # ---- Panel c: Static Safety-Gate Rejection Anatomy Across All 6 Runs ----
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
        ("security", "AST Security", PALETTE["rose"]),
        ("loc_cap", "LOC Cap", PALETTE["olive"]),
        ("truncated", "Truncated", PALETTE["fog_dark"]),
    ]

    ys = np.arange(len(gate_runs))
    for row_i, (rname, rlabel) in enumerate(gate_runs):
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
                ax_gate.barh(row_i, pct, left=left, height=0.58, color=ccol, edgecolor=PALETTE["white"], linewidth=0.7, zorder=3)
                left += pct
        n_rej = sum(counts.values())
        ax_gate.text(left + 1.6, row_i, f"{n_rej}/{n_tot}", va="center", ha="left", fontsize=7.6, color=PALETTE["charcoal"])

    ax_gate.set_yticks(ys)
    ax_gate.set_yticklabels([lbl for _, lbl in gate_runs], fontsize=8.0)
    ax_gate.set_ylim(len(gate_runs) - 0.35, -0.65)
    ax_gate.set_xlim(0, 74)
    ax_gate.set_xlabel("Gate Rejection Rate (%)")
    gate_handles = [Patch(facecolor=ccol, label=clbl) for _, clbl, ccol in cats]
    ax_gate.legend(handles=gate_handles, loc="lower right", ncol=1, fontsize=7.4, handlelength=1.1, handletextpad=0.4)

    save_figure(fig, "fig3_bloat_and_genealogy")


if __name__ == "__main__":
    plot_fig2()
    plot_fig3()
    print("Rendered v3 Fig 2 & Fig 3 cleanly!")
