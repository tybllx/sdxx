"""Render Nature-grade v4 preview Figure 1: EvoHarness Closed-Loop RSI Architecture.

Outputs editable SVG (svg.fonttype='none'), vector PDF (pdf.fonttype=42), and 300 DPI PNG
strictly to e:\\sdxx\\report\\figures\\previews\\v4\\ (preserving v1 history and not touching formal dir).

Polished details:
- Proper LaTeX math notation for splits and harnesses (D_evo, D_val, H_0, H*).
- Clean white-masked labels crossing the vertical Isolation Barrier (zero line-through-text collisions).
- Compact, balanced box proportions across both panels (no oversized blocks, zero drop shadows).
- Uniform typography across Panel b workflow stages and generous margin around the bounded repair loop.
- ZERO internal titles, ZERO result numbers, ZERO explanatory prose.
"""

from __future__ import annotations

from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Circle, FancyArrowPatch, FancyBboxPatch, Polygon
import numpy as np

ROOT = Path(r"e:\sdxx")
OUT_DIR = ROOT / "report" / "figures" / "previews" / "v4_zh"
ART_DIR = Path(r"C:\Users\Tyb\.gemini\antigravity\brain\efc5cdcf-717d-4280-8b64-68749cded34e\previews_v4_zh")
OUT_DIR.mkdir(parents=True, exist_ok=True)
ART_DIR.mkdir(parents=True, exist_ok=True)

P = {
    "terracotta": "#C46542",
    "terracotta_dark": "#863B20",
    "terracotta_tint": "#FAF0EC",
    "terracotta_light": "#DF9B80",
    "moss": "#557A4B",
    "moss_light": "#9BB491",
    "moss_tint": "#EFF4ED",
    "slate": "#5D6EA3",
    "slate_light": "#8B98C0",
    "slate_tint": "#EFF1F7",
    "sand": "#C99563",
    "sand_tint": "#FBF5EE",
    "olive": "#A4983F",
    "olive_tint": "#F7F6EB",
    "rose": "#B87F90",
    "rose_tint": "#F8F0F2",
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
    "text.color": P["charcoal"],
    "figure.facecolor": P["white"],
    "axes.facecolor": P["white"],
    "savefig.facecolor": P["white"],
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
    "svg.fonttype": "none",
})


def rbox(ax, x, y, w, h, fc, ec, lw=1.05, rad=0.12, ls="-", zo=3):
    patch = FancyBboxPatch(
        (x, y), w, h,
        boxstyle=f"round,pad=0.0,rounding_size={rad}",
        facecolor=fc, edgecolor=ec, linewidth=lw, linestyle=ls, zorder=zo,
    )
    ax.add_patch(patch)
    return patch


def arrow(ax, p1, p2, col=None, lw=1.25, ls="-", rad=0.0, zo=4, head=5.0):
    col = col or P["charcoal"]
    arr = FancyArrowPatch(
        p1, p2,
        connectionstyle=f"arc3,rad={rad}",
        arrowstyle=f"-|>,head_length={head},head_width={head*0.52}",
        linewidth=lw, linestyle=ls, color=col, zorder=zo,
        shrinkA=0, shrinkB=0,
    )
    ax.add_patch(arr)
    return arr


def ortho_arrow(ax, pts, col=None, lw=1.25, ls="-", zo=4, head=5.0):
    col = col or P["charcoal"]
    if len(pts) > 2:
        xs = [p[0] for p in pts[:-1]]
        ys = [p[1] for p in pts[:-1]]
        ax.plot(xs, ys, color=col, linewidth=lw, linestyle=ls, solid_capstyle="round", solid_joinstyle="round", zorder=zo)
    arrow(ax, pts[-2], pts[-1], col=col, lw=lw, ls=ls, rad=0.0, zo=zo, head=head)


def draw_mini_tree(ax, cx, cy, col):
    pts = [(cx - 0.15, cy), (cx + 0.01, cy + 0.095), (cx + 0.01, cy - 0.095), (cx + 0.16, cy + 0.095)]
    for i, j in ((0, 1), (0, 2), (1, 3)):
        ax.plot([pts[i][0], pts[j][0]], [pts[i][1], pts[j][1]], color=col, lw=0.95, zorder=5)
    for idx, (px, py) in enumerate(pts):
        fc = P["terracotta"] if idx == 3 else P["white"]
        ax.add_patch(Circle((px, py), 0.042, facecolor=fc, edgecolor=col, lw=0.9, zorder=6))


def draw_mini_lock(ax, cx, cy, col):
    t = np.linspace(0, np.pi, 30)
    ax.plot(cx + 0.068 * np.cos(t), cy + 0.035 + 0.075 * np.sin(t), color=col, lw=1.0, zorder=6)
    rbox(ax, cx - 0.095, cy - 0.095, 0.19, 0.14, P["white"], col, lw=0.95, rad=0.025, zo=6)
    ax.add_patch(Circle((cx, cy - 0.025), 0.022, facecolor=col, edgecolor="none", zorder=7))


def draw_mini_shield(ax, cx, cy, col):
    verts = [
        (cx, cy + 0.12),
        (cx + 0.10, cy + 0.075),
        (cx + 0.09, cy - 0.035),
        (cx, cy - 0.12),
        (cx - 0.09, cy - 0.035),
        (cx - 0.10, cy + 0.075),
    ]
    ax.add_patch(Polygon(verts, closed=True, facecolor=P["white"], edgecolor=col, lw=1.0, zorder=6))
    ax.plot([cx - 0.04, cx - 0.01, cx + 0.05], [cy - 0.005, cy - 0.035, cy + 0.04], color=col, lw=1.0, zorder=7)


def plot_fig1() -> None:
    fig = plt.figure(figsize=(13.6, 5.15))
    ax = fig.add_axes([0.01, 0.02, 0.98, 0.96])
    ax.set_xlim(0.0, 13.95)
    ax.set_ylim(-0.08, 5.25)
    ax.set_aspect("equal")
    ax.axis("off")

    white_mask = dict(facecolor=P["white"], edgecolor="none", pad=1.6)

    # =========================================================================
    # Panel a: Outer Recursive Self-Improvement Loop & Zero-Leakage Isolation
    # =========================================================================
    ax.text(0.10, 5.02, "a", fontsize=13.0, fontweight="bold", color=P["charcoal"], va="bottom", ha="left")

    # Compact outer frame for the active Evolution Loop
    rbox(ax, 0.28, 2.24, 9.04, 2.68, "#FCFAF8", P["terracotta_light"], lw=0.9, rad=0.16, ls="-", zo=1)

    # 1) Branching Archive
    rbox(ax, 0.54, 3.82, 2.16, 0.84, P["sand_tint"], P["sand"], lw=1.15, rad=0.11, zo=3)
    draw_mini_tree(ax, 0.84, 4.24, P["sand"])
    ax.text(1.76, 4.36, "分支档案库", ha="center", va="center", fontsize=8.7, fontweight="bold", color=P["charcoal"], zorder=5)
    ax.text(1.76, 4.07, "UCB 谱系选择", ha="center", va="center", fontsize=7.4, color=P["muted"], zorder=5)

    # 2) Meta-Improver
    rbox(ax, 3.42, 3.82, 2.32, 0.84, P["terracotta_tint"], P["terracotta"], lw=1.35, rad=0.11, zo=3)
    ax.text(4.58, 4.36, "元改进器", ha="center", va="center", fontsize=8.9, fontweight="bold", color=P["terracotta_dark"], zorder=5)
    ax.text(4.58, 4.07, "轨迹驱动代码变异", ha="center", va="center", fontsize=7.4, color=P["muted"], zorder=5)

    # 3) Static AST Gate
    rbox(ax, 6.48, 3.82, 2.58, 0.84, P["olive_tint"], P["olive"], lw=1.15, rad=0.11, zo=3)
    draw_mini_shield(ax, 6.76, 4.24, P["olive"])
    ax.text(7.90, 4.36, "静态 AST 门控", ha="center", va="center", fontsize=8.7, fontweight="bold", color=P["charcoal"], zorder=5)
    ax.text(7.90, 4.07, "白名单 | LOC 上限 | 防作弊", ha="center", va="center", fontsize=7.1, color=P["muted"], zorder=5)

    # Discard terminal (compact)
    rbox(ax, 7.82, 2.50, 1.24, 0.46, P["rose_tint"], P["rose"], lw=1.0, rad=0.09, ls="--", zo=3)
    ax.text(8.44, 2.73, "丢弃", ha="center", va="center", fontsize=8.0, fontweight="bold", color=P["rose"], zorder=5)

    # 4) Sandboxed Evaluator
    rbox(ax, 3.42, 2.48, 3.68, 0.92, P["moss_tint"], P["moss"], lw=1.15, rad=0.11, zo=3)
    ax.text(5.26, 3.14, "沙盒评估器", ha="center", va="center", fontsize=8.8, fontweight="bold", color=P["moss"], zorder=5)
    rbox(ax, 3.59, 2.60, 1.54, 0.39, P["slate_tint"], P["slate"], lw=0.95, rad=0.07, zo=4)
    draw_mini_lock(ax, 3.78, 2.795, P["slate"])
    ax.text(4.48, 2.795, "冻结 LLM", ha="center", va="center", fontsize=7.6, fontweight="bold", color=P["slate"], zorder=5)

    rbox(ax, 5.26, 2.60, 1.66, 0.39, P["white"], P["moss"], lw=0.95, rad=0.07, zo=4)
    ax.text(6.09, 2.795, "隔离沙盒", ha="center", va="center", fontsize=7.6, color=P["charcoal"], zorder=5)

    # 5) Evolution Split D_evo
    rbox(ax, 0.54, 2.48, 2.16, 0.92, P["slate_tint"], P["slate"], lw=1.05, rad=0.11, zo=3)
    ax.text(1.62, 3.10, r"演化集 $\mathcal{D}_{\mathrm{evo}}$", ha="center", va="center", fontsize=8.6, fontweight="bold", color=P["charcoal"], zorder=5)
    ax.text(1.62, 2.77, "适应度 | 错误轨迹", ha="center", va="center", fontsize=7.4, color=P["muted"], zorder=5)

    # --- Loop Arrows ---
    arrow(ax, (2.70, 4.24), (3.40, 4.24), col=P["terracotta"], lw=1.5)
    ax.text(3.05, 4.37, "父代", ha="center", va="bottom", fontsize=7.5, color=P["terracotta_dark"])

    arrow(ax, (5.74, 4.24), (6.46, 4.24), col=P["terracotta"], lw=1.5)
    ax.text(6.10, 4.37, "候选代码", ha="center", va="bottom", fontsize=7.5, color=P["terracotta_dark"])

    arrow(ax, (8.44, 3.82), (8.44, 2.98), col=P["rose"], lw=1.15, ls="--")
    ax.text(8.54, 3.40, "拦截", ha="left", va="center", fontsize=7.4, color=P["rose"])

    ortho_arrow(ax, [(7.12, 3.82), (7.12, 3.61), (6.09, 3.61), (6.09, 3.42)], col=P["moss"], lw=1.4)
    ax.text(7.20, 3.62, "通过", ha="left", va="center", fontsize=7.4, color=P["moss"])

    arrow(ax, (3.42, 2.94), (2.72, 2.94), col=P["moss"], lw=1.4)
    ax.text(3.07, 3.06, "评分", ha="center", va="bottom", fontsize=7.4, color=P["moss"])

    arrow(ax, (1.62, 3.40), (1.62, 3.80), col=P["sand"], lw=1.4)
    ax.text(1.52, 3.60, "更新", ha="right", va="center", fontsize=7.4, color=P["charcoal"])

    ortho_arrow(ax, [(2.32, 3.40), (2.32, 3.61), (4.58, 3.61), (4.58, 3.80)], col=P["slate"], lw=1.25, ls=":")
    ax.text(3.45, 3.67, "诊断轨迹", ha="center", va="bottom", fontsize=7.4, color=P["slate"])

    # --- Strict Isolation Barrier + Compact Right Evaluation Column ---
    barrier_x = 9.88
    ax.plot([barrier_x, barrier_x], [2.24, 4.92], color=P["fog_dark"], lw=1.2, linestyle=(0, (4, 3)), zorder=2)
    ax.text(barrier_x, 5.00, "数据隔离墙", ha="center", va="bottom", fontsize=7.5, color=P["muted"])

    # Validation Audit Box (compact proportions matching left boxes)
    rbox(ax, 10.42, 3.82, 3.26, 0.84, P["slate_tint"], P["slate"], lw=1.05, rad=0.11, zo=3)
    ax.text(12.05, 4.36, r"验证审计集 $\mathcal{D}_{\mathrm{val}}$", ha="center", va="center", fontsize=8.6, fontweight="bold", color=P["charcoal"], zorder=5)
    ax.text(12.05, 4.07, "只读泛化监控", ha="center", va="center", fontsize=7.4, color=P["muted"], zorder=5)

    # Held-Out Transfer Suites (compact proportions)
    rbox(ax, 10.42, 2.38, 3.26, 1.12, P["white"], P["slate"], lw=1.15, rad=0.11, zo=3)
    ax.text(12.05, 3.26, "留出迁移基准", ha="center", va="center", fontsize=8.7, fontweight="bold", color=P["slate"], zorder=5)
    chip_w = 0.94
    chip_specs = [
        (10.56, "同分布合成", P["slate_tint"], P["slate"]),
        (11.58, "跨分布调试", P["moss_tint"], P["moss"]),
        (12.60, "高难度套件", P["terracotta_tint"], P["terracotta"]),
    ]
    for cx, clbl, cfc, cec in chip_specs:
        rbox(ax, cx, 2.54, chip_w, 0.50, cfc, cec, lw=0.9, rad=0.07, zo=4)
        ax.text(cx + chip_w / 2.0, 2.79, clbl, ha="center", va="center", fontsize=7.4, fontweight="bold", color=P["charcoal"], zorder=5)

    # One-way transfer arrows with crisp white-masked labels (zero dashed-line overlap!)
    ortho_arrow(ax, [(9.06, 4.24), (10.40, 4.24)], col=P["fog_dark"], lw=1.2, ls="--")
    ax.text(barrier_x, 4.42, "审计", ha="center", va="center", fontsize=7.4, color=P["muted"], bbox=white_mask, zorder=6)

    ortho_arrow(ax, [(9.32, 2.94), (10.40, 2.94)], col=P["terracotta"], lw=1.55)
    ax.text(barrier_x, 3.13, r"最优 $H^*$", ha="center", va="center", fontsize=7.8, fontweight="bold",
            color=P["terracotta_dark"], bbox=white_mask, zorder=6)

    # =========================================================================
    # Panel b: Inner Harness Control-Flow Mutation (Gen-0 H_0 vs. Evolved H*)
    # =========================================================================
    ax.text(0.10, 1.84, "b", fontsize=13.0, fontweight="bold", color=P["charcoal"], va="bottom", ha="left")
    ax.plot([0.28, 13.68], [1.96, 1.96], color=P["grid"], lw=0.85, zorder=1)

    # Row 1: Gen-0 Baseline H_0
    rbox(ax, 0.28, 1.24, 1.38, 0.46, P["slate_tint"], P["slate"], lw=1.05, rad=0.09, zo=3)
    ax.text(0.97, 1.47, r"初始 $H_0$", ha="center", va="center", fontsize=8.5, fontweight="bold", color=P["slate"], zorder=5)

    h0_nodes = [
        (2.14, 1.46, "任务规范", P["white"], P["fog_dark"]),
        (4.12, 1.84, "单次 LLM 调用", P["slate_tint"], P["slate"]),
        (6.48, 1.54, "代码提取", P["white"], P["fog_dark"]),
        (8.54, 1.40, "提交", P["fog_light"], P["fog_dark"]),
    ]
    for i, (nx, nw, nlbl, nfc, nec) in enumerate(h0_nodes):
        rbox(ax, nx, 1.26, nw, 0.42, nfc, nec, lw=0.95, rad=0.08, zo=3)
        ax.text(nx + nw / 2.0, 1.47, nlbl, ha="center", va="center", fontsize=7.9, color=P["charcoal"], zorder=5)
        if i > 0:
            prev_x, prev_w = h0_nodes[i - 1][0], h0_nodes[i - 1][1]
            arrow(ax, (prev_x + prev_w, 1.47), (nx - 0.02, 1.47), col=P["fog_dark"], lw=1.15)
    arrow(ax, (1.66, 1.47), (2.12, 1.47), col=P["slate"], lw=1.15)

    # Vertical RSI transition indicator
    arrow(ax, (0.97, 1.24), (0.97, 0.90), col=P["terracotta"], lw=1.55)
    ax.text(1.07, 1.07, "RSI", ha="left", va="center", fontsize=7.5, fontweight="bold", color=P["terracotta_dark"])

    # Row 2: Autonomous Evolved Harness H*
    rbox(ax, 0.28, 0.40, 1.38, 0.46, P["terracotta_tint"], P["terracotta"], lw=1.35, rad=0.09, zo=3)
    ax.text(0.97, 0.63, r"演化 $H^*$", ha="center", va="center", fontsize=8.5, fontweight="bold", color=P["terracotta_dark"], zorder=5)

    hs_nodes = [
        (2.14, 1.66, "契约初稿", P["terracotta_tint"], P["terracotta"]),
        (4.30, 1.70, "公开沙盒验证", P["moss_tint"], P["moss"]),
        (6.50, 1.72, "轨迹修复", P["terracotta_tint"], P["terracotta"]),
        (8.72, 1.80, "规范自测", P["sand_tint"], P["sand"]),
        (11.02, 1.54, "回滚守卫", P["olive_tint"], P["olive"]),
        (12.90, 0.78, "输出", P["terracotta"], P["terracotta_dark"]),
    ]
    for i, (nx, nw, nlbl, nfc, nec) in enumerate(hs_nodes):
        rbox(ax, nx, 0.42, nw, 0.42, nfc, nec, lw=1.05, rad=0.08, zo=3)
        tc = P["white"] if i == len(hs_nodes) - 1 else P["charcoal"]
        fw = "bold" if i == len(hs_nodes) - 1 else "normal"
        ax.text(nx + nw / 2.0, 0.63, nlbl, ha="center", va="center", fontsize=7.9, fontweight=fw, color=tc, zorder=5)

    arrow(ax, (1.66, 0.63), (2.12, 0.63), col=P["terracotta"], lw=1.3)
    arrow(ax, (3.80, 0.63), (4.28, 0.63), col=P["terracotta"], lw=1.3)
    arrow(ax, (6.00, 0.63), (6.48, 0.63), col=P["rose"], lw=1.25)
    ax.text(6.24, 0.71, "失败", ha="center", va="bottom", fontsize=7.2, color=P["rose"])

    # Bounded repair feedback loop underneath with generous breathing room
    ortho_arrow(ax, [(7.36, 0.42), (7.36, 0.17), (5.15, 0.17), (5.15, 0.40)], col=P["terracotta"], lw=1.2)
    ax.text(6.255, 0.08, "有界修复循环", ha="center", va="top", fontsize=7.3, color=P["muted"])

    # Public pass bypass cleanly arcing above Trace Repair
    ortho_arrow(ax, [(5.15, 0.84), (5.15, 1.05), (9.62, 1.05), (9.62, 0.86)], col=P["moss"], lw=1.3)
    ax.text(7.38, 1.08, "公开测试通过", ha="center", va="bottom", fontsize=7.3, color=P["moss"])

    arrow(ax, (10.52, 0.63), (11.00, 0.63), col=P["sand"], lw=1.3)
    arrow(ax, (12.56, 0.63), (12.88, 0.63), col=P["terracotta_dark"], lw=1.35)

    fig.savefig(OUT_DIR / "fig1_architecture.svg", bbox_inches="tight", pad_inches=0.06)
    fig.savefig(OUT_DIR / "fig1_architecture.pdf", bbox_inches="tight", pad_inches=0.06)
    fig.savefig(OUT_DIR / "fig1_architecture.png", dpi=300, bbox_inches="tight", pad_inches=0.06)
    fig.savefig(ART_DIR / "fig1_architecture.png", dpi=300, bbox_inches="tight", pad_inches=0.06)
    plt.close(fig)


if __name__ == "__main__":
    plot_fig1()
    print("Rendered polished v4 Fig 1 (SVG + PDF + PNG) cleanly!")
