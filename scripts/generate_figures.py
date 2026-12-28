"""Generate publication-grade vector PDF figures and LaTeX summary snippets from real run logs."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import numpy as np


ROOT = Path(r"e:\sdxx")
RUNS_DIR = ROOT / "runs"
FIG_DIR = ROOT / "report" / "figures"
FIG_DIR.mkdir(parents=True, exist_ok=True)

# Configure clean academic font supporting Chinese + English
plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False
plt.rcParams["axes.spines.top"] = False
plt.rcParams["axes.spines.right"] = False
plt.rcParams["figure.dpi"] = 180
plt.rcParams["savefig.bbox"] = "tight"


def load_json(path: Path) -> Dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def plot_evolution_curves() -> None:
    """Figure 2: Multi-generation evolution curves across variants (Evo Pass, Val Pass, Goodhart Gap)."""
    variant_specs = [
        ("full_seed42", "EvoHarness-Full (Seed 42)", "#1f5a8c", "-", "o", 2.4),
        ("full_seed123", "EvoHarness-Full (Seed 123)", "#2b8cbe", "--", "s", 2.0),
        ("no_archive_seed42", "w/o Archive (Greedy)", "#d95f02", "-.", "^", 1.9),
        ("no_trace_seed42", "w/o Trace (Scalar Only)", "#7570b3", ":", "D", 1.9),
        ("no_penalty_seed42", "w/o Cost/LOC Penalty", "#1b9e77", "--", "v", 1.8),
    ]

    fig, axes = plt.subplots(1, 3, figsize=(14.5, 4.3))

    for rname, label, color, ls, marker, lw in variant_specs:
        hist_path = RUNS_DIR / rname / "history.json"
        if not hist_path.exists():
            continue
        hist = load_json(hist_path)
        gens = [h["generation"] for h in hist]
        evo_pass = [h["best_evo_pass"] * 100 for h in hist]
        val_pass = [h["best_val_pass_overall"] * 100 for h in hist]
        gap = [(h["best_evo_pass"] - float(h["best_node_evo_val_pass"] or 0.0)) * 100 for h in hist]

        axes[0].plot(gens, evo_pass, label=label, color=color, linestyle=ls, marker=marker, linewidth=lw, markersize=5.5)
        axes[1].plot(gens, val_pass, label=label, color=color, linestyle=ls, marker=marker, linewidth=lw, markersize=5.5)
        axes[2].plot(gens, gap, label=label, color=color, linestyle=ls, marker=marker, linewidth=lw, markersize=5.0)

    axes[0].set_title("(a) 内环进化集 $D_{\\mathrm{evo}}$ 隐藏测试通过率", fontsize=11, fontweight="bold")
    axes[0].set_xlabel("进化代数 (Generation)")
    axes[0].set_ylabel("隐藏测试通过率 (%)")
    axes[0].set_ylim(45, 105)
    axes[0].grid(alpha=0.25, linestyle="--")

    axes[1].set_title("(b) 被动验证集 $D_{\\mathrm{val}}$ 最优泛化通过率", fontsize=11, fontweight="bold")
    axes[1].set_xlabel("进化代数 (Generation)")
    axes[1].set_ylabel("隐藏测试通过率 (%)")
    axes[1].set_ylim(45, 105)
    axes[1].grid(alpha=0.25, linestyle="--")

    axes[2].set_title("(c) Goodhart 泛化鸿沟 ($D_{\\mathrm{evo}} - D_{\\mathrm{val}}$)", fontsize=11, fontweight="bold")
    axes[2].set_xlabel("进化代数 (Generation)")
    axes[2].set_ylabel("内环-验证差值 (百分点)")
    axes[2].axhline(0, color="gray", linewidth=0.9, linestyle="-")
    axes[2].grid(alpha=0.25, linestyle="--")

    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper center", bbox_to_anchor=(0.5, 1.07), ncol=3, frameon=False, fontsize=9.2)
    plt.tight_layout()
    fig.savefig(FIG_DIR / "fig_evolution_curves.pdf")
    fig.savefig(FIG_DIR / "fig_evolution_curves.png")
    plt.close(fig)


def plot_final_comparison() -> None:
    """Figure 3: Held-out D_test_id, D_test_ood, and Overall Pass Rate bar chart."""
    eval_path = RUNS_DIR / "final_test_evaluation.json"
    if not eval_path.exists():
        return
    data = load_json(eval_path)
    methods = data["methods"]

    order = [
        ("H0_Naive_ZeroShot", "H0 零样本基线"),
        ("Baseline_BestOfN_6", "等预算 Best-of-N (N=6)"),
        ("Baseline_Fixed_Reflexion", "人工 Reflexion 修复环"),
        ("Evolved_no_trace_seed42", "消融: w/o 轨迹诊断"),
        ("Evolved_no_archive_seed42", "消融: w/o 谱系档案"),
        ("Evolved_no_penalty_seed42", "消融: w/o 成本惩罚"),
        ("Evolved_full_seed42", "EvoHarness-Full (s42)"),
        ("Evolved_full_seed123", "EvoHarness-Full (s123)"),
        ("Ref_Thinking_ZeroShot", "参考: 内置思维链模式"),
    ]
    present = [(k, lbl) for k, lbl in order if k in methods]
    labels = [lbl for _, lbl in present]
    id_scores = [methods[k]["test_id"]["hidden_pass_rate"] * 100 for k, _ in present]
    ood_scores = [methods[k]["test_ood"]["hidden_pass_rate"] * 100 for k, _ in present]
    all_scores = [methods[k]["overall_pass_rate"] * 100 for k, _ in present]

    x = np.arange(len(present))
    w = 0.25
    fig, ax = plt.subplots(figsize=(13.2, 4.8))
    b1 = ax.bar(x - w, id_scores, w, label="同分布留出集 $D_{\\mathrm{test\\_id}}$ (24题)", color="#3274a1")
    b2 = ax.bar(x, ood_scores, w, label="跨模态 OOD 调试集 $D_{\\mathrm{test\\_ood}}$ (16题)", color="#e1812c")
    b3 = ax.bar(x + w, all_scores, w, label="总体留出集 (40题)", color="#3a923a")

    for bars in (b1, b2, b3):
        for bar in bars:
            h = bar.get_height()
            ax.annotate(
                f"{h:.1f}",
                xy=(bar.get_x() + bar.get_width() / 2, h),
                xytext=(0, 2.5),
                textcoords="offset points",
                ha="center",
                va="bottom",
                fontsize=7.3,
            )

    ax.set_ylabel("隐藏测试严格通过率 (%)")
    ax.set_title("各对照基线、消融变体与 EvoHarness 在完全未见留出测试集上的泛化对比", fontsize=11.5, fontweight="bold")
    ax.set_xticks(x)
    ax.set_xticklabels(labels, rotation=20, ha="right", fontsize=8.8)
    ax.set_ylim(0, 108)
    ax.grid(axis="y", alpha=0.25, linestyle="--")
    ax.legend(loc="upper left", frameon=True, framealpha=0.9, fontsize=8.8)

    plt.tight_layout()
    fig.savefig(FIG_DIR / "fig_final_comparison.pdf")
    fig.savefig(FIG_DIR / "fig_final_comparison.png")
    plt.close(fig)


def plot_pareto_and_bloat() -> None:
    """Figure 4: Left = Accuracy vs Avg Token Pareto Frontier; Right = Code Bloat (LOC) trajectory."""
    eval_path = RUNS_DIR / "final_test_evaluation.json"
    if not eval_path.exists():
        return
    data = load_json(eval_path)
    methods = data["methods"]

    fig, axes = plt.subplots(1, 2, figsize=(13.0, 4.5))

    # Panel A: Pareto scatter on held-out 40 tasks
    ax = axes[0]
    styles = {
        "H0_Naive_ZeroShot": ("H0 零样本", "#7f7f7f", "o"),
        "Baseline_BestOfN_6": ("Best-of-N (N=6)", "#d62728", "X"),
        "Baseline_Fixed_Reflexion": ("人工 Reflexion", "#ff7f0e", "s"),
        "Ref_Thinking_ZeroShot": ("内置思维链 (参考)", "#9467bd", "*"),
        "Evolved_no_archive_seed42": ("w/o Archive", "#8c564b", "^"),
        "Evolved_no_trace_seed42": ("w/o Trace", "#e377c2", "D"),
        "Evolved_no_penalty_seed42": ("w/o Cost Penalty", "#17becf", "v"),
        "Evolved_full_seed42": ("EvoHarness-Full (s42)", "#1f5a8c", "P"),
        "Evolved_full_seed123": ("EvoHarness-Full (s123)", "#2ca02c", "P"),
    }

    pts = []
    for k, (lbl, col, mk) in styles.items():
        if k not in methods:
            continue
        tok = methods[k]["overall_avg_tokens"]
        acc = methods[k]["overall_pass_rate"] * 100
        sz = 140 if "full" in k or "Thinking" in k else 95
        ax.scatter(tok, acc, color=col, marker=mk, s=sz, edgecolors="black", linewidths=0.7, zorder=4)
        offset_y = 6 if "s123" not in k else -13
        ax.annotate(lbl, (tok, acc), xytext=(6, offset_y), textcoords="offset points", fontsize=8.0, color=col, fontweight="bold" if "full" in k else "normal")
        pts.append((tok, acc))

    # Compute Pareto frontier (lower tokens, higher acc)
    pts.sort(key=lambda p: (p[0], -p[1]))
    frontier = []
    best_acc = -1.0
    for tok, acc in pts:
        if acc > best_acc:
            frontier.append((tok, acc))
            best_acc = acc
    if len(frontier) >= 2:
        ax.plot([p[0] for p in frontier], [p[1] for p in frontier], linestyle="--", color="#1f5a8c", alpha=0.6, linewidth=1.6, label="效率-性能帕累托前沿")

    ax.set_xlabel("单题平均推理消耗 (Total Tokens)")
    ax.set_ylabel("留出集总通过率 (40题, %)")
    ax.set_title("(a) 留出测试集上的算力效率--准确率帕累托前沿", fontsize=10.8, fontweight="bold")
    ax.grid(alpha=0.25, linestyle="--")
    ax.legend(loc="lower right", frameon=True, fontsize=8.5)

    # Panel B: LOC & Token evolution comparing Full vs w/o Cost Penalty
    ax2 = axes[1]
    for rname, lbl, col, ls in [
        ("full_seed42", "EvoHarness-Full (含成本/LOC正则)", "#1f5a8c", "-"),
        ("full_seed123", "EvoHarness-Full (Seed 123)", "#2ca02c", "--"),
        ("no_penalty_seed42", "Ablation: w/o Cost/LOC Penalty", "#d95f02", "-."),
    ]:
        hp = RUNS_DIR / rname / "history.json"
        if not hp.exists():
            continue
        hist = load_json(hp)
        gens = [h["generation"] for h in hist]
        locs = [h["best_loc"] for h in hist]
        ax2.plot(gens, locs, label=lbl, color=col, linestyle=ls, marker="o", linewidth=2.0)

    ax2.axhline(160, color="gray", linestyle=":", linewidth=1.2, label="简洁度惩罚阈值 $L_0=160$")
    ax2.set_xlabel("进化代数 (Generation)")
    ax2.set_ylabel("最优 Harness 有效代码行数 (LOC)")
    ax2.set_title("(b) 正则化对 Harness 代码膨胀（Code Bloat）的抑制", fontsize=10.8, fontweight="bold")
    ax2.grid(alpha=0.25, linestyle="--")
    ax2.legend(loc="upper left", frameon=True, fontsize=8.3)

    plt.tight_layout()
    fig.savefig(FIG_DIR / "fig_pareto_efficiency.pdf")
    fig.savefig(FIG_DIR / "fig_pareto_efficiency.png")
    plt.close(fig)


def plot_lineage_and_errors() -> None:
    """Figure 5: Panel A = Genealogy DAG of full_seed42; Panel B = Error Taxonomy shift H0 vs Best."""
    arch_path = RUNS_DIR / "full_seed42" / "archive.json"
    eval_path = RUNS_DIR / "final_test_evaluation.json"
    if not arch_path.exists() or not eval_path.exists():
        return
    arch = load_json(arch_path)
    nodes = arch["nodes"]
    eval_data = load_json(eval_path)

    fig, axes = plt.subplots(1, 2, figsize=(13.8, 4.8), gridspec_kw={"width_ratios": [1.25, 1.0]})

    # Panel A: Genealogy DAG
    ax = axes[0]
    by_gen: Dict[int, List[str]] = {}
    for nid in arch["order"]:
        g = nodes[nid]["generation"]
        by_gen.setdefault(g, []).append(nid)

    pos = {}
    for g, nids in sorted(by_gen.items()):
        m = len(nids)
        for idx, nid in enumerate(nids):
            y = 0.0 if m == 1 else (idx - (m - 1) / 2.0) * 1.1
            pos[nid] = (g, y)

    # Draw edges first
    for nid in arch["order"]:
        pid = nodes[nid]["parent_id"]
        if pid and pid in pos:
            x0, y0 = pos[pid]
            x1, y1 = pos[nid]
            ax.annotate(
                "",
                xy=(x1 - 0.16, y1),
                xytext=(x0 + 0.16, y0),
                arrowprops=dict(arrowstyle="-|>", color="#6b7280", lw=1.2, connectionstyle="arc3,rad=0.06"),
            )

    best_val_id = max(
        [n for n in nodes.values() if n["status"] in ("accepted", "evaluated_suboptimal")],
        key=lambda n: (float(n.get("pass_rate_val") or 0.0), n["fitness_evo"]),
    )["node_id"]

    for nid in arch["order"]:
        nd = nodes[nid]
        x, y = pos[nid]
        st = nd["status"]
        if st == "rejected_gate":
            fc, ec = "#fee2e2", "#dc2626"
            txt = f"{nid}\n门禁拦截"
        elif st == "evaluated_suboptimal":
            fc, ec = "#fef3c7", "#d97706"
            txt = f"{nid}\nE:{nd['pass_rate_evo']*100:.0f}% V:{(nd['pass_rate_val'] or 0)*100:.0f}%"
        else:
            fc, ec = ("#bbf7d0", "#15803d") if nid == best_val_id else ("#dbeafe", "#1d4ed8")
            txt = f"{nid}{'*' if nid == best_val_id else ''}\nE:{nd['pass_rate_evo']*100:.0f}% V:{(nd['pass_rate_val'] or 0)*100:.0f}%"
        bbox = dict(boxstyle="round,pad=0.32", facecolor=fc, edgecolor=ec, linewidth=2.0 if nid == best_val_id else 1.2)
        ax.text(x, y, txt, ha="center", va="center", fontsize=7.6, bbox=bbox, fontweight="bold" if nid == best_val_id else "normal")

    ax.set_xlim(-0.7, max(by_gen.keys()) + 0.7)
    ax.set_ylim(-1.6, 1.6)
    ax.set_xlabel("进化代数 (Generation)")
    ax.set_yticks([])
    ax.set_title("(a) EvoHarness-Full (Seed 42) 进化谱系图（E: $D_{\\mathrm{evo}}$, V: $D_{\\mathrm{val}}$）", fontsize=10.3, fontweight="bold")
    legend_patches = [
        mpatches.Patch(facecolor="#bbf7d0", edgecolor="#15803d", label="最优泛化节点 (*)"),
        mpatches.Patch(facecolor="#dbeafe", edgecolor="#1d4ed8", label="晋级档案节点"),
        mpatches.Patch(facecolor="#fef3c7", edgecolor="#d97706", label="退化回滚节点"),
        mpatches.Patch(facecolor="#fee2e2", edgecolor="#dc2626", label="安全门禁拦截"),
    ]
    ax.legend(handles=legend_patches, loc="lower center", ncol=2, frameon=True, fontsize=7.6)

    # Panel B: Error Taxonomy Shift on 40 Held-Out Test Tasks
    ax2 = axes[1]
    compare_keys = [
        ("H0_Naive_ZeroShot", "H0 零样本"),
        ("Baseline_BestOfN_6", "Best-of-N"),
        ("Baseline_Fixed_Reflexion", "人工 Reflexion"),
        ("Evolved_full_seed42", "EvoHarness (s42)"),
    ]
    cats = ["PASS", "AssertionError", "Runtime/Type/Key", "Timeout/Syntax/Other"]

    def bucket(et: str) -> str:
        if et == "PASS":
            return "PASS"
        if et == "AssertionError":
            return "AssertionError"
        if et in ("TypeError", "ValueError", "KeyError", "IndexError", "AttributeError", "NameError", "ZeroDivisionError", "RecursionError"):
            return "Runtime/Type/Key"
        return "Timeout/Syntax/Other"

    matrix = []
    xlbls = []
    for mk, lbl in compare_keys:
        if mk not in eval_data["methods"]:
            continue
        xlbls.append(lbl)
        tasks = eval_data["methods"][mk]["test_id"]["per_task"] + eval_data["methods"][mk]["test_ood"]["per_task"]
        cnt = Counter(bucket(t["hidden_error_type"]) for t in tasks)
        matrix.append([cnt[c] for c in cats])

    arr = np.array(matrix, dtype=float)
    x2 = np.arange(len(xlbls))
    bottom = np.zeros(len(xlbls))
    cat_colors = ["#2ca02c", "#ff7f0e", "#d62728", "#7f7f7f"]
    cat_labels = ["全部通过 (PASS)", "逻辑/边界断言失败 (AssertionError)", "运行时异常 (Type/Value/Key/Index)", "超时/语法/其他"]
    for j in range(len(cats)):
        ax2.bar(x2, arr[:, j], bottom=bottom, width=0.52, color=cat_colors[j], label=cat_labels[j])
        for i in range(len(xlbls)):
            if arr[i, j] >= 2:
                ax2.text(x2[i], bottom[i] + arr[i, j] / 2.0, f"{int(arr[i, j])}", ha="center", va="center", color="white", fontsize=8.5, fontweight="bold")
        bottom += arr[:, j]

    ax2.set_xticks(x2)
    ax2.set_xticklabels(xlbls, fontsize=8.6)
    ax2.set_ylabel("留出测试集题数 (总计 40 题)")
    ax2.set_ylim(0, 44)
    ax2.set_title("(b) 留出测试集错误类型分布演化", fontsize=10.3, fontweight="bold")
    ax2.legend(loc="upper right", frameon=True, fontsize=7.6)

    plt.tight_layout()
    fig.savefig(FIG_DIR / "fig_lineage_and_errors.pdf")
    fig.savefig(FIG_DIR / "fig_lineage_and_errors.png")
    plt.close(fig)


def main() -> None:
    plot_evolution_curves()
    plot_final_comparison()
    plot_pareto_and_bloat()
    plot_lineage_and_errors()
    print("Generated all figures in:", FIG_DIR)


if __name__ == "__main__":
    main()
