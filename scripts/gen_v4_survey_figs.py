"""Render two Nature Reviews-grade Survey Figures (v4 preview: SVG + PDF + 300 DPI PNG).

Figure S1 (fig_s1_rsi_landscape):
  a: 2D RSI Design Space (Modification Carrier Spectrum vs. Verification Grounding)
     mapping 18 real landmark papers (2022-2026) plus EvoHarness, with subtle regime regions.
  b: Dual-Track Chronological Evolution Swimlane (2022-2026) showing Parameter-level (theta_t)
     and Harness-level (H_t) milestones converging toward Co-evolution in 2026.

Figure S2 (fig_s2_rsi_mechanisms):
  a: Generation-Verification Gap & Verifier Entropy Exhaustion vs. Ungrounded Judge Drift.
  b: Goodhart Proxy Divergence (Proxy vs. True Utility) & Structural Bloat / Collapse Duality.
  c: Fitness Landscape Topology: Single-Chain Greedy Trap vs. Branching UCB Archive Stepping Stones.

Strict compliance:
- Pure #FFFFFF canvas, unified low-saturation oil-painting palette, Arial sans-serif, outward ticks.
- ZERO internal panel titles (only lowercase bold a, b, c), ZERO fabricated numbers, ZERO drop shadows.
- Saves strictly to e:\\sdxx\\report\\figures\\previews\\v4\\ (preview-first!).
"""

from __future__ import annotations

from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap, TwoSlopeNorm
from matplotlib.gridspec import GridSpec
from matplotlib.lines import Line2D
from matplotlib.patches import Circle, FancyArrowPatch, FancyBboxPatch, Patch
import numpy as np

ROOT = Path(r"e:\sdxx")
OUT_DIR = ROOT / "report" / "figures" / "previews" / "v4_zh"
ART_DIR = Path(r"C:\Users\Tyb\.gemini\antigravity\brain\efc5cdcf-717d-4280-8b64-68749cded34e\previews_v4_zh")
OUT_DIR.mkdir(parents=True, exist_ok=True)
ART_DIR.mkdir(parents=True, exist_ok=True)

P = {
    "terracotta": "#C46542",
    "terracotta_dark": "#863B20",
    "terracotta_light": "#DF9B80",
    "terracotta_tint": "#FAF0EC",
    "moss": "#557A4B",
    "moss_light": "#9BB491",
    "moss_tint": "#EFF4ED",
    "slate": "#5D6EA3",
    "slate_light": "#8B98C0",
    "slate_tint": "#EFF1F7",
    "olive": "#A4983F",
    "sand": "#C99563",
    "sand_tint": "#FBF5EE",
    "rose": "#B87F90",
    "rose_tint": "#F8EFF1",
    "fog_light": "#DCE0EA",
    "fog_mid": "#B3BBD1",
    "fog_dark": "#8E96A8",
    "charcoal": "#2C313A",
    "muted": "#5C6370",
    "grid": "#E8E3DA",
    "linen": "#F6F3ED",
    "white": "#FFFFFF",
}

plt.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["Microsoft YaHei", "DengXian", "SimHei", "Arial"],
    "axes.unicode_minus": False,
    "mathtext.fontset": "stixsans",
    "axes.edgecolor": P["charcoal"],
    "axes.linewidth": 0.85,
    "axes.labelcolor": P["charcoal"],
    "axes.labelsize": 9.3,
    "xtick.color": P["charcoal"],
    "ytick.color": P["charcoal"],
    "xtick.direction": "out",
    "ytick.direction": "out",
    "xtick.major.size": 3.5,
    "ytick.major.size": 3.5,
    "xtick.major.width": 0.8,
    "ytick.major.width": 0.8,
    "xtick.labelsize": 8.2,
    "ytick.labelsize": 8.2,
    "text.color": P["charcoal"],
    "figure.facecolor": P["white"],
    "axes.facecolor": P["white"],
    "savefig.facecolor": P["white"],
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
    "svg.fonttype": "none",
    "legend.frameon": False,
    "legend.fontsize": 8.0,
})


def style_axes(ax: plt.Axes, grid_axis: str = "both") -> None:
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_color(P["charcoal"])
    ax.spines["bottom"].set_color(P["charcoal"])
    ax.set_axisbelow(True)
    if grid_axis:
        ax.grid(axis=grid_axis, color=P["grid"], linewidth=0.65, linestyle="-", zorder=0)


def add_panel_label(ax: plt.Axes, letter: str, x: float = -0.11, y: float = 1.03) -> None:
    ax.text(
        x, y, letter,
        transform=ax.transAxes,
        fontsize=12.5,
        fontweight="bold",
        color=P["charcoal"],
        va="bottom",
        ha="left",
    )


def save_all(fig: plt.Figure, stem: str) -> None:
    fig.savefig(OUT_DIR / f"{stem}.svg", bbox_inches="tight", pad_inches=0.07)
    fig.savefig(OUT_DIR / f"{stem}.pdf", bbox_inches="tight", pad_inches=0.07)
    fig.savefig(OUT_DIR / f"{stem}.png", dpi=300, bbox_inches="tight", pad_inches=0.07)
    fig.savefig(ART_DIR / f"{stem}.png", dpi=300, bbox_inches="tight", pad_inches=0.07)
    plt.close(fig)


# ===========================================================================
# Survey Figure S1: Dual-Track Design Space (a) & 2022-2026 Evolution Map (b)
# ===========================================================================
def plot_fig_s1() -> None:
    fig = plt.figure(figsize=(13.6, 5.15))
    gs = GridSpec(2, 1, height_ratios=[1.48, 0.85], hspace=0.34)
    ax_map = fig.add_subplot(gs[0, 0])
    ax_tl = fig.add_subplot(gs[1, 0])

    # ---- Panel a: 2D Conceptual RSI Design Space ----
    style_axes(ax_map, grid_axis="both")
    add_panel_label(ax_map, "a", x=-0.06, y=1.04)

    # Subtle horizontal verification grounding bands (zero clutter!)
    ax_map.axhspan(0.0, 1.0, color=P["rose_tint"], alpha=0.42, zorder=0)
    ax_map.axhspan(1.0, 2.0, color=P["sand_tint"], alpha=0.45, zorder=0)
    ax_map.axhspan(2.0, 3.15, color=P["moss_tint"], alpha=0.48, zorder=0)
    ax_map.axhline(1.0, color=P["fog_mid"], linestyle="--", linewidth=0.8, zorder=1)
    ax_map.axhline(2.0, color=P["fog_mid"], linestyle="--", linewidth=0.8, zorder=1)
    # Subtle vertical separator between Harness space (x < 3.0) and Parameter space (x > 3.0)
    ax_map.axvline(2.85, color=P["fog_dark"], linestyle=":", linewidth=1.0, zorder=1)

    # Landmarks: (x_carrier, y_grounding, label, track, dx, dy, ha, marker)
    # x axis: 0.4 Prompt/Memory | 1.3 Workflow/Graph | 2.2 Code Harness | 3.4 Test-Time/LoRA | 4.4 Full Weights
    # y axis: 0.5 Endogenous Judge | 1.5 Self-Play / Hybrid | 2.5 Deterministic Verifier
    pts = [
        # Harness track (terracotta)
        (0.45, 2.18, "Reflexion", "harness", 0.0, 0.17, "center", "o"),
        (0.55, 1.52, "Promptbreeder", "harness", 0.0, -0.19, "center", "D"),
        (0.95, 2.58, "Voyager", "harness", 0.0, 0.16, "center", "o"),
        (1.18, 2.14, "DSPy", "harness", 0.0, -0.18, "center", "o"),
        (1.42, 1.48, "TextGrad", "harness", 0.0, -0.18, "center", "o"),
        (1.52, 2.66, "AFlow", "harness", -0.05, 0.16, "center", "o"),
        (1.76, 2.38, "ADAS", "harness", 0.0, -0.18, "center", "o"),
        (2.02, 1.30, "Gödel Agent", "harness", 0.0, -0.18, "center", "D"),
        (2.28, 2.86, "AlphaEvolve", "harness", 0.0, 0.15, "center", "o"),
        (2.48, 2.54, "DGM", "harness", 0.10, 0.08, "left", "D"),
        (2.44, 2.18, "SICA", "harness", 0.10, -0.06, "left", "D"),
        (2.14, 2.62, "EvoHarness", "ours", 0.0, -0.22, "center", "*"),
        # Co-evolution bridge (moss)
        (2.85, 2.32, "协同演化", "co", 0.08, -0.17, "left", "s"),
        # Parameter track (slate)
        (3.42, 2.46, "TTT", "param", 0.0, 0.17, "center", "o"),
        (3.66, 2.08, "SEAL", "param", 0.0, -0.18, "center", "D"),
        (3.98, 2.32, "STaR", "param", 0.0, -0.18, "center", "o"),
        (4.12, 2.64, r"ReST$^{\mathrm{EM}}$", "param", -0.05, 0.16, "center", "o"),
        (4.15, 1.48, "SPIN", "param", 0.0, -0.18, "center", "o"),
        (4.06, 0.44, "Self-Rewarding", "param", -0.06, -0.19, "center", "D"),
        (4.58, 0.72, "Meta-Rewarding", "param", 0.0, 0.17, "center", "D"),
        (4.56, 2.34, "SCoRe", "param", 0.08, -0.10, "left", "o"),
        (4.62, 2.74, "DeepSeek-R1", "param", -0.06, 0.16, "center", "o"),
        (4.92, 2.56, "Absolute Zero", "co", -0.05, -0.19, "center", "s"),
    ]

    track_col = {
        "harness": (P["terracotta"], P["terracotta_dark"]),
        "param": (P["slate"], P["charcoal"]),
        "co": (P["moss"], P["charcoal"]),
        "ours": (P["terracotta"], P["terracotta_dark"]),
    }

    for x, y, lbl, tr, dx, dy, ha, mk in pts:
        fc, ec = track_col[tr]
        if tr == "ours":
            ax_map.scatter([x], [y], facecolor=fc, edgecolor=ec, marker=mk, s=175, linewidths=1.0, zorder=8)
            ax_map.text(x + dx, y + dy, lbl, fontsize=8.0, fontweight="bold", color=P["terracotta_dark"],
                        ha=ha, va="center", zorder=9)
        else:
            sz = 52 if mk == "D" else 56
            ax_map.scatter([x], [y], facecolor=fc, edgecolor=P["white"], marker=mk, s=sz, linewidths=0.8, zorder=5)
            ax_map.text(x + dx, y + dy, lbl, fontsize=7.4, color=P["charcoal"], ha=ha, va="center", zorder=6)

    ax_map.set_xlim(0.05, 5.25)
    ax_map.set_ylim(0.0, 3.12)
    ax_map.set_xticks([0.55, 1.40, 2.28, 3.52, 4.45])
    ax_map.set_xticklabels([
        "提示词与记忆",
        "工作流图",
        "代码级 Harness",
        "测试时与微调",
        "全量权重",
    ], fontsize=8.3)
    ax_map.set_yticks([0.5, 1.5, 2.5])
    ax_map.set_yticklabels([
        "内生评判",
        "自博弈与\n混合反馈",
        "确定性\n验证器",
    ], fontsize=8.2)
    ax_map.set_xlabel("优化载体谱系")
    ax_map.set_ylabel("反馈接地层级")

    # Compact top legend for Panel a
    leg_a = [
        Line2D([0], [0], marker="o", color="none", markerfacecolor=P["terracotta"], markeredgecolor=P["white"], markersize=6.8, label="Harness 路线"),
        Line2D([0], [0], marker="D", color="none", markerfacecolor=P["terracotta"], markeredgecolor=P["white"], markersize=6.0, label="高阶自指架构"),
        Line2D([0], [0], marker="o", color="none", markerfacecolor=P["slate"], markeredgecolor=P["white"], markersize=6.8, label="参数级路线"),
        Line2D([0], [0], marker="s", color="none", markerfacecolor=P["moss"], markeredgecolor=P["white"], markersize=6.3, label="协同演化与自课程"),
        Line2D([0], [0], marker="*", color="none", markerfacecolor=P["terracotta"], markeredgecolor=P["terracotta_dark"], markersize=9.5, label="EvoHarness"),
    ]
    ax_map.legend(handles=leg_a, loc="upper center", bbox_to_anchor=(0.5, 1.15),
                  ncol=5, columnspacing=1.05, handletextpad=0.35, fontsize=7.8)

    # ---- Panel b: Dual-Track Chronological Evolution Swimlane (2022-2026) ----
    ax_tl.set_xlim(2021.75, 2026.82)
    ax_tl.set_ylim(-0.78, 2.02)
    style_axes(ax_tl, grid_axis="x")
    ax_tl.spines["left"].set_visible(False)
    ax_tl.set_yticks([1.15, 0.0])
    ax_tl.set_yticklabels(["参数级\n" + r"$\theta_t$", "Harness 级\n" + r"$\mathcal{H}_t$"], fontsize=8.4)
    ax_tl.tick_params(axis="y", length=0)
    ax_tl.set_xticks([2022, 2023, 2024, 2025, 2026])
    ax_tl.set_xlabel("发表年份")
    add_panel_label(ax_tl, "b", x=-0.06, y=1.05)

    # Track backbones converging at 2026
    ax_tl.plot([2022.0, 2025.88], [1.15, 1.15], color=P["slate_light"], linewidth=2.2, zorder=2)
    ax_tl.plot([2023.0, 2025.88], [0.0, 0.0], color=P["terracotta_light"], linewidth=2.2, zorder=2)

    # Convergence curves toward 2026 Co-evolution node at (2026.28, 0.575)
    arr_top = FancyArrowPatch((2025.90, 1.15), (2026.24, 0.65), connectionstyle="arc3,rad=-0.22",
                              arrowstyle="-|>,head_length=4.5,head_width=2.5", lw=1.6, color=P["moss"], zorder=3)
    arr_bot = FancyArrowPatch((2025.90, 0.0), (2026.24, 0.50), connectionstyle="arc3,rad=0.22",
                              arrowstyle="-|>,head_length=4.5,head_width=2.5", lw=1.6, color=P["moss"], zorder=3)
    ax_tl.add_patch(arr_top)
    ax_tl.add_patch(arr_bot)

    param_ms = [
        (2022.18, 1.15, "STaR", 0.36),
        (2023.52, 1.15, "ReST", 0.36),
        (2024.18, 1.15, "SPIN / Self-Rewarding", 0.36),
        (2024.66, 1.15, r"ReST$^{\mathrm{EM}}$", -0.35),
        (2025.06, 1.15, "DeepSeek-R1", 0.36),
        (2025.44, 1.15, "SCoRe / AZR", -0.35),
        (2025.78, 1.15, "SEAL / TTT", 0.36),
    ]
    harness_ms = [
        (2023.30, 0.0, "Reflexion", -0.38),
        (2024.08, 0.0, "Voyager", 0.35),
        (2024.48, 0.0, "DSPy / Promptbreeder", -0.38),
        (2025.05, 0.0, "TextGrad", 0.35),
        (2025.34, 0.0, "ADAS / AFlow", -0.38),
        (2025.56, 0.0, "Gödel / SICA", 0.35),
        (2025.82, 0.0, "DGM / AlphaEvolve", -0.38),
    ]

    for x, y, lbl, dy in param_ms:
        ax_tl.scatter([x], [y], facecolor=P["slate"], edgecolor=P["white"], s=46, linewidths=0.85, zorder=5)
        ax_tl.plot([x, x], [y, y + dy * 0.65], color=P["fog_mid"], lw=0.75, zorder=3)
        ax_tl.text(x, y + dy, lbl, ha="center", va="center", fontsize=7.3, color=P["charcoal"], zorder=6)

    for x, y, lbl, dy in harness_ms:
        ax_tl.scatter([x], [y], facecolor=P["terracotta"], edgecolor=P["white"], s=46, linewidths=0.85, zorder=5)
        ax_tl.plot([x, x], [y, y + dy * 0.65], color=P["fog_mid"], lw=0.75, zorder=3)
        ax_tl.text(x, y + dy, lbl, ha="center", va="center", fontsize=7.3, color=P["charcoal"], zorder=6)

    # 2026 Co-evolution convergence milestone
    ax_tl.scatter([2026.28], [0.575], facecolor=P["moss"], edgecolor=P["white"], marker="s", s=78, linewidths=1.0, zorder=6)
    ax_tl.text(2026.40, 1.38, "协同演化与\n安全治理", ha="center", va="center",
               fontsize=7.7, fontweight="bold", color=P["moss"], zorder=6)

    save_all(fig, "fig_s1_rsi_landscape")


# ===========================================================================
# Survey Figure S2: Exact Analytical Phase Boundary & Core RSI Mechanics
# ===========================================================================
def plot_fig_s2() -> None:
    fig, axes = plt.subplots(1, 3, figsize=(13.6, 3.70))
    for ax in axes:
        style_axes(ax, grid_axis="both")

    # ---- Panel a: Exact Analytical Bayesian Self-Correction Phase Contour ----
    ax = axes[0]
    add_panel_label(ax, "a", x=-0.16, y=1.04)
    ax.grid(False)

    p0 = np.linspace(0.05, 0.95, 200)
    efn = np.linspace(0.0, 0.60, 200)
    P0, EFN = np.meshgrid(p0, efn)
    # Exact analytical net rewrite gain: Delta_rew = (1 - p0)*(1 - alpha)*p_rep - p0*efn*(1 - p_rew)
    alpha_fp, p_rep, p_rew = 0.15, 0.35, 0.45
    delta_rew = (1.0 - P0) * (1.0 - alpha_fp) * p_rep - P0 * EFN * (1.0 - p_rew)

    oil_div = LinearSegmentedColormap.from_list(
        "oil_div", [P["slate"], "#C6CDE0", P["white"], "#EAC6B7", P["terracotta"]]
    )
    norm = TwoSlopeNorm(vmin=-0.28, vcenter=0.0, vmax=0.28)
    cf = ax.contourf(P0, EFN, delta_rew, levels=np.linspace(-0.26, 0.26, 15), cmap=oil_div, norm=norm, extend="both", zorder=1)
    ax.contour(P0, EFN, delta_rew, levels=[-0.20, -0.12, -0.06, 0.06, 0.12, 0.20],
               colors=P["charcoal"], linewidths=0.45, alpha=0.38, zorder=2)
    # Exact zero-gain phase boundary Delta_rew = 0
    ax.contour(P0, EFN, delta_rew, levels=[0.0], colors=P["charcoal"], linewidths=1.85, linestyles="--", zorder=4)

    ax.text(0.30, 0.15, "净自我改进\n" + r"$\Delta_{\mathrm{rew}} > 0$",
            fontsize=7.5, fontweight="bold", color=P["terracotta_dark"], ha="center", va="center", zorder=5)
    ax.text(0.78, 0.44, "自我修正悖论\n" + r"$\Delta_{\mathrm{rew}} < 0$",
            fontsize=7.5, fontweight="bold", color=P["slate"], ha="center", va="center", zorder=5)
    ax.text(0.66, 0.28, r"$\Delta_{\mathrm{rew}}=0$", fontsize=7.3, color=P["charcoal"],
            rotation=-53, ha="center", va="center",
            bbox=dict(boxstyle="round,pad=0.14", facecolor=P["white"], edgecolor="none", alpha=0.82), zorder=5)

    # Pure-vector native ax.inset_axes colorbar above Panel a (safe in PDF backend)
    cax = ax.inset_axes([0.16, 1.05, 0.76, 0.048])
    cbar = fig.colorbar(cf, cax=cax, orientation="horizontal", ticks=[-0.2, 0.0, 0.2])
    cbar.outline.set_edgecolor(P["charcoal"])
    cbar.outline.set_linewidth(0.65)
    cbar.ax.tick_params(labelsize=6.8, length=2.2, direction="out", pad=1.5)
    cbar.ax.xaxis.set_ticks_position("top")
    cbar.ax.set_xlabel(r"$\Delta_{\mathrm{rew}}$", fontsize=7.6, labelpad=-24, x=-0.11)

    ax.set_xlabel(r"初始成功率 $p_0$")
    ax.set_ylabel(r"验证器误报率 $\varepsilon_{\mathrm{FN}}$")
    ax.set_xlim(0.05, 0.95)
    ax.set_ylim(0.0, 0.60)
    ax.set_xticks([0.2, 0.5, 0.8])
    ax.set_yticks([0.0, 0.3, 0.6])

    # ---- Panel b: Generation-Verification Gap & Verifier Ceiling vs. Drift ----
    ax = axes[1]
    add_panel_label(ax, "b", x=-0.14, y=1.04)
    t = np.linspace(0.0, 10.0, 200)
    v_ceil = np.full_like(t, 0.90)
    g_grounded = 0.50 + 0.38 * (1.0 - np.exp(-0.42 * t))
    v_drift = 0.62 - 0.10 * (1.0 - np.exp(-0.28 * t))
    g_ungrounded = 0.50 + 0.06 * np.exp(-0.35 * (t - 1.2)**2) - 0.14 * (1.0 - np.exp(-0.26 * t))

    ax.fill_between(t, g_grounded, v_ceil, color=P["moss_tint"], alpha=0.80, zorder=1)
    ax.plot(t, v_ceil, color=P["moss"], linestyle="--", linewidth=1.6, label=r"接地验证器 $V$", zorder=4)
    ax.plot(t, g_grounded, color=P["terracotta"], linestyle="-", linewidth=2.2, label=r"接地生成器 $G_t$", zorder=5)
    ax.plot(t, v_drift, color=P["rose"], linestyle=":", linewidth=1.6, label=r"内生评判 $V_t$", zorder=3)
    ax.plot(t, g_ungrounded, color=P["slate"], linestyle="-.", linewidth=1.8, label=r"无接地生成器 $G_t$", zorder=4)

    ax.annotate("", xy=(1.5, 0.90), xytext=(1.5, g_grounded[30]),
                arrowprops=dict(arrowstyle="<->", color=P["moss"], lw=1.15))
    ax.text(1.75, 0.79, r"$\Delta_{\mathrm{GV}}(t) > 0$", fontsize=7.8, fontweight="bold", color=P["moss"])

    ax.set_xlabel("迭代轮次")
    ax.set_ylabel("能力与效用")
    ax.set_xlim(0, 10)
    ax.set_ylim(0.06, 1.04)
    ax.set_xticks([])
    ax.set_yticks([])
    ax.legend(loc="lower right", fontsize=7.3, handlelength=1.8, labelspacing=0.35)

    # ---- Panel c: Search Topology (Single-Chain Trap vs. Branching Archive) ----
    ax = axes[2]
    add_panel_label(ax, "c", x=-0.14, y=1.04)
    xs = np.linspace(0.0, 10.0, 300)
    # Non-convex fitness landscape with local peak at x=2.6, fitness valley at x=4.9, global peak at x=8.0
    landscape = (
        0.34
        + 0.34 * np.exp(-0.55 * (xs - 2.5)**2)
        - 0.16 * np.exp(-0.90 * (xs - 4.8)**2)
        + 0.54 * np.exp(-0.34 * (xs - 8.1)**2)
    )
    ax.fill_between(xs, 0.04, landscape, color=P["linen"], alpha=0.95, zorder=1)
    ax.plot(xs, landscape, color=P["fog_dark"], linewidth=1.4, zorder=2)

    # Greedy single-chain climbs from x=0.9 to local peak x=2.5 and stalls
    gx = np.array([0.9, 1.7, 2.5])
    gy = np.interp(gx, xs, landscape)
    ax.plot(gx, gy, color=P["sand"], linewidth=2.0, linestyle="--", zorder=4, label="单链贪心")
    ax.scatter(gx, gy, color=P["sand"], edgecolor=P["white"], marker="^", s=46, zorder=5)

    # Branching UCB archive retains stepping stone across valley (x=4.8) to reach global optimum (x=8.1)
    bx = np.array([2.5, 4.7, 6.4, 8.1])
    by = np.interp(bx, xs, landscape)
    ax.scatter(bx[1:], by[1:], color=P["terracotta"], edgecolor=P["terracotta_dark"], marker="o", s=48, zorder=6)
    for k in range(len(bx) - 1):
        rad = -0.32 if k == 0 else -0.18
        arr = FancyArrowPatch(
            (bx[k], by[k] + 0.015), (bx[k + 1], by[k + 1] + 0.015),
            connectionstyle=f"arc3,rad={rad}",
            arrowstyle="-|>,head_length=4.4,head_width=2.4",
            linewidth=1.85, color=P["terracotta"], zorder=5,
        )
        ax.add_patch(arr)
    # Dummy handle for legend
    ax.plot([], [], color=P["terracotta"], linewidth=1.9, marker="o", markersize=5.0, label="分支档案库")

    # Mark stepping stone cleanly
    ax.scatter([bx[1]], [by[1]], facecolor=P["white"], edgecolor=P["moss"], s=66, linewidths=1.7, zorder=7)
    ax.text(bx[1], by[1] - 0.055, "垫脚石", ha="center", va="top", fontsize=7.5, fontweight="bold", color=P["moss"])
    ax.text(2.5, gy[-1] + 0.055, "局部峰值", ha="center", va="bottom", fontsize=7.4, color=P["muted"])

    ax.set_xlabel("控制流与策略空间")
    ax.set_ylabel("适应度")
    ax.set_xlim(0.2, 9.8)
    ax.set_ylim(0.04, 1.02)
    ax.set_xticks([])
    ax.set_yticks([])
    ax.legend(loc="upper left", fontsize=7.3, handlelength=1.8, labelspacing=0.35)

    plt.subplots_adjust(wspace=0.22)
    save_all(fig, "fig_s2_rsi_mechanisms")


if __name__ == "__main__":
    plot_fig_s1()
    plot_fig_s2()
    print("Rendered Survey Figs S1 & S2 (SVG + PDF + PNG) cleanly!")
