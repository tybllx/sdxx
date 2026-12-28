"""DGM-inspired evolutionary archive managing Harness lineage, branching, and rollback."""

from __future__ import annotations

import json
import math
import random
from dataclasses import dataclass, asdict, field
from pathlib import Path
from typing import Any, Dict, List, Optional


@dataclass
class ArchiveNode:
    node_id: str
    parent_id: Optional[str]
    generation: int
    status: str  # "accepted" | "evaluated_suboptimal" | "rejected_gate" | "rejected_error"
    hypothesis: str
    changes_summary: str
    loc: int
    pass_rate_evo: float = 0.0
    public_pass_rate_evo: float = 0.0
    fitness_evo: float = -1.0
    pass_rate_val: Optional[float] = None
    public_pass_rate_val: Optional[float] = None
    avg_tokens_evo: float = 0.0
    avg_calls_evo: float = 0.0
    avg_execs_evo: float = 0.0
    error_breakdown_evo: Dict[str, int] = field(default_factory=dict)
    gate_violations: List[str] = field(default_factory=list)
    children_count: int = 0
    source_path: str = ""
    diff_path: str = ""
    eval_evo_path: str = ""
    eval_val_path: str = ""


class EvolutionArchive:
    """Maintains an open-ended lineage DAG of evaluated Agent Harnesses."""

    def __init__(self, use_archive: bool = True, exploration_alpha: float = 0.08, seed: int = 42) -> None:
        self.use_archive = use_archive
        self.exploration_alpha = exploration_alpha
        self.rng = random.Random(seed)
        self.nodes: Dict[str, ArchiveNode] = {}
        self.order: List[str] = []

    def add_node(self, node: ArchiveNode) -> None:
        self.nodes[node.node_id] = node
        self.order.append(node.node_id)
        if node.parent_id and node.parent_id in self.nodes:
            self.nodes[node.parent_id].children_count += 1

    def valid_nodes(self) -> List[ArchiveNode]:
        return [
            self.nodes[nid]
            for nid in self.order
            if self.nodes[nid].status in ("accepted", "evaluated_suboptimal")
        ]

    def accepted_nodes(self) -> List[ArchiveNode]:
        return [self.nodes[nid] for nid in self.order if self.nodes[nid].status == "accepted"]

    def best_node_by_evo(self) -> ArchiveNode:
        pool = self.valid_nodes()
        if not pool:
            raise RuntimeError("Archive has no valid evaluated nodes.")
        return max(pool, key=lambda n: (n.fitness_evo, n.pass_rate_evo, -n.avg_tokens_evo))

    def best_node_by_val(self) -> ArchiveNode:
        pool = [n for n in self.valid_nodes() if n.pass_rate_val is not None]
        if not pool:
            return self.best_node_by_evo()
        return max(
            pool,
            key=lambda n: (
                float(n.pass_rate_val or 0.0),
                n.fitness_evo,
                -n.avg_tokens_evo,
            ),
        )

    def select_parent(self, candidate_index: int = 0) -> ArchiveNode:
        """
        Select a parent node for the next mutation.

        - If `use_archive=False` (Greedy Hill-Climbing ablation): always return the
          single highest-fitness node so far.
        - If `use_archive=True` (Full DGM-style Archive): balance exploitation (fitness)
          and exploration (fewer children / structural diversity). For candidate_index == 0,
          pick the top exploitation-exploration UCB node; for subsequent siblings in the
          same generation, sample probabilistically from accepted archive nodes to foster
          multi-branch diversity and escape local optima.
        """
        if not self.use_archive:
            return self.best_node_by_evo()

        pool = self.accepted_nodes() or self.valid_nodes()
        if len(pool) == 1:
            return pool[0]

        scored = []
        for n in pool:
            ucb = n.fitness_evo + self.exploration_alpha / (1.0 + n.children_count)
            scored.append((ucb, n))
        scored.sort(key=lambda x: x[0], reverse=True)

        if candidate_index == 0:
            return scored[0][1]

        # Softmax sampling over UCB scores for sibling diversity
        temp = 0.06
        max_s = scored[0][0]
        weights = [math.exp((s - max_s) / temp) for s, _ in scored]
        total = sum(weights)
        probs = [w / total for w in weights]
        r = self.rng.random()
        cum = 0.0
        for p, (_, node) in zip(probs, scored):
            cum += p
            if r <= cum:
                return node
        return scored[0][1]

    def lineage_summary(self, max_entries: int = 10) -> str:
        """Compact genealogy table for Meta-Improver context (EVO metrics ONLY; never VAL)."""
        lines = [
            "NodeID | Parent | Gen | Status | EvoPass | PubPass | Fitness | AvgCalls | AvgTok | LOC | Summary"
        ]
        recent = [self.nodes[nid] for nid in self.order[-max_entries:]]
        for n in recent:
            summary = (n.changes_summary or n.hypothesis or "").replace("\n", " ")[:90]
            lines.append(
                f"{n.node_id} | {n.parent_id or '-'} | {n.generation} | {n.status} | "
                f"{n.pass_rate_evo:.3f} | {n.public_pass_rate_evo:.3f} | {n.fitness_evo:.3f} | "
                f"{n.avg_calls_evo:.2f} | {n.avg_tokens_evo:.0f} | {n.loc} | {summary}"
            )
        return "\n".join(lines)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "use_archive": self.use_archive,
            "exploration_alpha": self.exploration_alpha,
            "order": self.order,
            "nodes": {nid: asdict(n) for nid, n in self.nodes.items()},
        }

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(self.to_dict(), indent=2, ensure_ascii=False), encoding="utf-8")
