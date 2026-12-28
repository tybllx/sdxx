"""Configuration dataclasses for EvoHarness experiments."""

from dataclasses import dataclass, field, asdict
from pathlib import Path
import json


@dataclass
class EvolutionConfig:
    """Full configuration for an EvoHarness RSI run."""

    run_name: str = "evoharness_full_seed42"
    seed: int = 42

    # API settings (read key and model from environment variables)
    base_url: str = "https://api.deepseek.com/v1/chat/completions"
    api_key_env: str = "EVA_LLM_A_API_KEY"
    model_env: str = "EVA_LLM_A_MODEL"
    fallback_model: str = "deepseek-flash"

    # Frozen solver budget caps (strictly enforced per task)
    solver_max_calls: int = 6
    solver_max_tokens: int = 16000
    solver_max_execs: int = 12
    solver_timeout_s: float = 3.0
    solver_thinking: bool = False  # Frozen non-thinking base LLM

    # Meta-Improver settings (outer RSI loop; 8192 accounts for shared reasoning+content budget)
    improver_thinking: bool = True
    improver_reasoning_effort: str = "low"
    improver_temperature: float = 0.7
    improver_max_tokens: int = 8192

    # Evolutionary loop parameters
    generations: int = 6
    candidates_per_gen: int = 2
    max_repair_attempts_on_gate: int = 1
    max_workers: int = 6

    # Multi-objective fitness penalties (anti-bloat & compute efficiency)
    lambda_tokens: float = 0.05
    lambda_loc: float = 0.02
    loc_threshold: int = 160
    exploration_alpha: float = 0.08

    # Ablation switches
    use_archive: bool = True
    use_trace_diagnosis: bool = True
    use_cost_penalty: bool = True
    use_safety_gate: bool = True

    # Paths (kept strictly on E: drive)
    project_root: str = r"e:\sdxx"
    benchmark_dir: str = r"e:\sdxx\data\tasks"
    runs_dir: str = r"e:\sdxx\runs"
    sandbox_tmp_dir: str = r"e:\sdxx\.sandbox_tmp"
    initial_harness_path: str = r"e:\sdxx\harnesses\h0_naive.py"

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(asdict(self), indent=2, ensure_ascii=False), encoding="utf-8")

    @classmethod
    def load(cls, path: Path) -> "EvolutionConfig":
        data = json.loads(path.read_text(encoding="utf-8"))
        return cls(**data)
