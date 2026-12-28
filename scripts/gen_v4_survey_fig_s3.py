"""Render Survey Figure S3 (v4 preview: SVG + PDF + 300 DPI PNG).

Figure S3 (fig_s3_bottlenecks_governance):
  a: Goodhart Proxy Divergence & Recursive Bloat / Tail-Loss Duality.
  b: Three-Tier Immutable Trust-Root & Defense-in-Depth Governance Architecture
     separating mutable evolution space from immutable verification and rollback gates.

Strict compliance:
- Pure #FFFFFF canvas, unified low-saturation oil-painting palette, Arial sans-serif, outward ticks.
- ZERO internal panel titles (only lowercase bold a, b), ZERO fabricated numbers, ZERO drop shadows.
"""

from __future__ import annotations

from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.gridspec import GridSpec
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch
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
    "text.color": P["charcoal"],
    "figure.facecolor": P["white"],
    "axes.facecolor": P["white"],
    "savefig.facecolor": P["white"],
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
    "svg.fonttype": "none",
    "legend.frameon": False,
    "legend.fontsize": 7.6,
})


def box(ax: plt.Axes, x: float, y: float, w: float, h: float, fc: str, ec: str,
        title: str, sub: str = "", lw: float = 1.05, title_color: str | None = None) -> None:
    patch = FancyBboxPatch(
        (x, y), w, h,
        boxstyle="round,pad=0.012,rounding_size=0.025",
        facecolor=fc, edgecolor=ec, linewidth=lw, zorder=3,
    )
    ax.add_patch(patch)
    tc = title_color or P["charcoal"]
    if sub:
        ax.text(x + w / 2, y + h * 0.64, title, ha="center", va="center",
                fontsize=8.2, fontweight="bold", color=tc, zorder=4)
        ax.text(x + w / 2, y + h * 0.30, sub, ha="center", va="center",
                fontsize=7.0, color=P["muted"], zorder=4)
    else:
        ax.text(x + w / 2, y + h / 2, title, ha="center", va="center",
                fontsize=8.0, fontweight="bold", color=tc, zorder=4)


def arrow(ax: plt.Axes, p0: tuple[float, float], p1: tuple[float, float],
          color: str, ls: str = "-", rad: float = 0.0, lw: float = 1.35) -> None:
    arr = FancyArrowPatch(
        p0, p1,
        connectionstyle=f"arc3,rad={rad}",
        arrowstyle="-|>,head_length=4.5,head_width=2.5",
        linestyle=ls, linewidth=lw, color=color, zorder=5,
    )
    ax.add_patch(arr)


def plot_fig_s3() -> None:
    fig = plt.figure(figsize=(13.6, 3.85))
    gs = GridSpec(1, 2, width_ratios=[1.0, 1.38], wspace=0.18)
    ax_a = fig.add_subplot(gs[0, 0])
    ax_b = fig.add_subplot(gs[0, 1])

    # ---- Panel a: Goodhart Divergence & Bloat / Tail-Loss Duality ----
    ax_a.spines["top"].set_visible(False)
    ax_a.spines["right"].set_visible(False)
    ax_a.set_axisbelow(True)
    ax_a.grid(axis="both", color=P["grid"], linewidth=0.65, linestyle="-", zorder=0)
    ax_a.text(-0.11, 1.04, "a", transform=ax_a.transAxes, fontsize=12.5,
              fontweight="bold", color=P["charcoal"], va="bottom", ha="left")

    x = np.linspace(0.0, 10.0, 220)
    proxy = 0.34 + 0.59 * (1.0 - np.exp(-0.34 * x))
    true_u = 0.34 + 0.38 * (1.0 - np.exp(-0.56 * x)) - 0.0088 * np.maximum(0.0, x - 3.6)**2
    bloat = 0.19 + 0.0076 * x**2

    x_star_i = int(np.argmax(true_u))
    x_star = x[x_star_i]
    mask_div = x >= x_star

    ax_a.fill_between(x[mask_div], true_u[mask_div], proxy[mask_div],
                      color=P["terracotta_tint"], alpha=0.88, zorder=1)
    ax_a.axvline(x_star, color=P["fog_dark"], linestyle=":", linewidth=1.1, zorder=2)

    ax_a.plot(x, proxy, color=P["terracotta"], linestyle="-", linewidth=2.1,
              label="代理演化目标", zorder=5)
    ax_a.plot(x, true_u, color=P["slate"], linestyle="-", linewidth=2.1,
              label="留出真实效用", zorder=5)
    ax_a.plot(x, bloat, color=P["olive"], linestyle="--", linewidth=1.7,
              label="代码膨胀与尾部退化", zorder=4)
    ax_a.scatter([x_star], [true_u[x_star_i]], color=P["slate"], edgecolor=P["white"], s=48, zorder=6)

    ax_a.text(x_star + 0.25, 0.23, "Goodhart\n拐点", fontsize=7.5, color=P["muted"], va="bottom")
    ax_a.text(7.0, 0.77, "代理–效用\n偏离区", fontsize=7.5, fontweight="bold",
              color=P["terracotta_dark"], ha="center", va="center", zorder=6)

    ax_a.set_xlabel("优化压力")
    ax_a.set_ylabel("效用与结构风险")
    ax_a.set_xlim(0.0, 10.0)
    ax_a.set_ylim(0.15, 1.02)
    ax_a.set_xticks([])
    ax_a.set_yticks([])
    ax_a.legend(loc="upper left", fontsize=7.5, handlelength=1.8, labelspacing=0.35)

    # ---- Panel b: Three-Tier Immutable Trust-Root Governance Architecture ----
    ax_b.set_xlim(0.0, 1.0)
    ax_b.set_ylim(0.0, 1.0)
    ax_b.axis("off")
    ax_b.text(-0.02, 1.04, "b", transform=ax_b.transAxes, fontsize=12.5,
              fontweight="bold", color=P["charcoal"], va="bottom", ha="left")

    # Background zone tint for Immutable Zone (bottom two tiers + archive)
    imm_zone = FancyBboxPatch(
        (0.02, 0.03), 0.96, 0.61,
        boxstyle="round,pad=0.01,rounding_size=0.02",
        facecolor=P["moss_tint"], edgecolor=P["moss_light"],
        linewidth=0.85, linestyle="--", alpha=0.45, zorder=0,
    )
    ax_b.add_patch(imm_zone)

    # Subtle mutable zone banner tint at top
    mut_zone = FancyBboxPatch(
        (0.02, 0.71), 0.96, 0.27,
        boxstyle="round,pad=0.01,rounding_size=0.02",
        facecolor=P["terracotta_tint"], edgecolor=P["terracotta_light"],
        linewidth=0.85, linestyle="-", alpha=0.45, zorder=0,
    )
    ax_b.add_patch(mut_zone)

    # Zone micro-tags placed cleanly at top-left of each zone with full headroom
    ax_b.text(0.045, 0.962, "可变演化空间", ha="left", va="top",
              fontsize=7.5, fontweight="bold", color=P["terracotta_dark"])
    ax_b.text(0.045, 0.622, "不可变信任边界", ha="left", va="top",
              fontsize=7.5, fontweight="bold", color=P["moss"])

    # Top Mutable Boxes
    box(ax_b, 0.06, 0.74, 0.42, 0.16, P["white"], P["terracotta"],
        "可变策略与 Harness", r"权重 $\theta_t$、提示词、控制代码 $\mathcal{H}_t$",
        title_color=P["terracotta_dark"])
    box(ax_b, 0.59, 0.74, 0.34, 0.16, P["white"], P["terracotta_light"],
        "元优化器", "失败轨迹诊断与候选变异")

    # Tier 2: Static Pre-Execution Gate (middle left)
    box(ax_b, 0.06, 0.36, 0.42, 0.16, P["sand_tint"], P["sand"],
        "静态准入门控", "AST 白名单、LOC 上限、词元预算",
        title_color=P["charcoal"])

    # Rejected sink badge (middle-right small clean pill)
    box(ax_b, 0.57, 0.39, 0.145, 0.10, P["rose_tint"], P["rose"],
        "隔离区", "", lw=0.95, title_color=P["terracotta_dark"])

    # Tier 1: Immutable Trust Root (bottom left)
    box(ax_b, 0.06, 0.07, 0.42, 0.16, P["white"], P["moss"],
        "不可变信任根", "隔离沙盒、冻结验证器、留出审计",
        title_color=P["moss"])

    # Tier 3: Branching Archive & Rollback (bottom-right tall box)
    box(ax_b, 0.755, 0.07, 0.20, 0.45, P["slate_tint"], P["slate"],
        "版本化档案库", "UCB 选择、\n复杂度惩罚\n与安全回滚",
        title_color=P["slate"])

    # Clockwise closed governance loop arrows:
    # Meta-Optimizer -> Mutable Policy / Harness (mutate)
    arrow(ax_b, (0.59, 0.82), (0.48, 0.82), P["terracotta"])
    ax_b.text(0.535, 0.845, "变异", fontsize=7.0, color=P["terracotta_dark"], ha="center", va="bottom")

    # Mutable Policy / Harness -> Static Gate (candidate)
    arrow(ax_b, (0.27, 0.74), (0.27, 0.52), P["terracotta_dark"])
    ax_b.text(0.285, 0.665, "候选方案", fontsize=7.0, color=P["terracotta_dark"], ha="left", va="center")

    # Static Gate -> Quarantine (reject)
    arrow(ax_b, (0.48, 0.44), (0.57, 0.44), P["rose"], ls="--")
    ax_b.text(0.525, 0.462, "拦截", fontsize=7.0, color=P["rose"], ha="center", va="bottom")

    # Static Gate -> Immutable Trust Root (pass)
    arrow(ax_b, (0.27, 0.36), (0.27, 0.23), P["moss"])
    ax_b.text(0.285, 0.295, "放行", fontsize=7.0, color=P["moss"], ha="left", va="center")

    # Immutable Trust Root -> Versioned Archive (grounded score)
    arrow(ax_b, (0.48, 0.15), (0.755, 0.15), P["moss"])
    ax_b.text(0.618, 0.175, "接地效用", fontsize=7.0, color=P["moss"], ha="center", va="bottom")

    # Versioned Archive -> Meta-Optimizer (parent selection / rollback)
    arrow(ax_b, (0.855, 0.52), (0.855, 0.74), P["slate"], ls="-")
    ax_b.text(0.840, 0.665, "选择与\n回滚", fontsize=7.0, color=P["slate"], ha="right", va="center")

    # Save SVG + PDF + 300 DPI PNG
    stem = "fig_s3_bottlenecks_governance"
    fig.savefig(OUT_DIR / f"{stem}.svg", bbox_inches="tight", pad_inches=0.07)
    fig.savefig(OUT_DIR / f"{stem}.pdf", bbox_inches="tight", pad_inches=0.07)
    fig.savefig(OUT_DIR / f"{stem}.png", dpi=300, bbox_inches="tight", pad_inches=0.07)
    fig.savefig(ART_DIR / f"{stem}.png", dpi=300, bbox_inches="tight", pad_inches=0.07)
    plt.close(fig)
    print(f"Rendered {stem} cleanly!")


if __name__ == "__main__":
    plot_fig_s3()
