# EvoHarness: 递归自我改进（RSI）综述与冻结参数框架级最小闭环实证

本项目为深圳大学研究生《深度学习》课程期末大作业完整代码仓库与中文 LaTeX 技术报告，包含两部分核心成果：

1. **递归自我改进（RSI）综述报告**（[report/main.pdf](report/main.pdf) 第一部分，第 1–4 章）：构建参数级（$\theta_t$）与框架级（$\mathcal{H}_t$）双轨形式化框架，系统梳理 2022–2026 年 35 篇代表性研究，推导生成--验证不对称性与不完美验证自我修正悖论的贝叶斯解析相界，剖析五大核心技术瓶颈并构建三层不可变信任根纵深治理架构。
2. **最小闭环实证系统 `EvoHarness` 与 100 题双难度基准**（第二部分，第 5–7 章及本仓库代码）：在冻结基础大模型参数（`deepseek-flash`，关闭内建思维链）条件下，自主诊断沙箱执行轨迹并持久化改写 Python 控制流源码 `harness.py`，在 100 道原创可验证任务（`AlgoDebug-Bench` 70 题 + 非饱和高难度 `AlgoDebug-Hard` 30 题）上完成 6 组进化/消融/因果干预运行与 70 道未见留出任务评测。

---

## 核心实验结果速览

- **多代控制流自主涌现**：`EvoHarness s42` 在无人工改写条件下，从 62 行单步脚本 `H0` 自主演化为 182 行四阶段控制流（契约枚举初稿 → 公开沙箱有界修复 → 规范条款对抗自测 → 公开测试回滚护栏），演化集（$n=18$）通过率由 **83.3% → 100.0%**，只读验证集（$n=12$）由 **75.0% → 83.3%**。
- **高难度迁移优势与过思考崩溃**：在非饱和难题集 `AlgoDebug-Hard`（$n=30$）上，外化沙箱执行反馈架构（`Reflexion` **66.7%**、`EvoHarness s42` **63.3%**）大幅领先无外部锚点的内建思维链参照（`Thinking` **36.7%**，出现 18/30 例空代码截断，McNemar $P=0.0225$）与高温盲采样（`Best-of-N` **50.0%**）；`EvoHarness s42` 独占攻克 **3 道**其余所有基线均失败的复杂任务，居五种方法之首。
- **四项可复现机理洞察**：源码逐代 `diff` 与日志法证同步揭示了小样本随机**赢家诅咒**（`n7 → n10` 仅改 1 行版本号）、无复杂度正则下的**结构性代码膨胀**（`No Penalty` 峰值 477 LOC、门控拦截率 58.3%）、因果干预（`Relaxed s123`）暴露的**静态门控安全--效用摩擦**（50.0% 拦截率），以及无外部真值校验自测导致的**自我修正悖论**（相对 `Zero-Shot` 呈现 4 胜 4 负抵消）。

---

## 仓库目录结构

```text
sdxx/
├── src/evoharness/          # 核心 RSI 引擎：AST 静态门控、隔离沙箱、预算客户端、UCB 分支档案、元改进器与基线
├── harnesses/h0_naive.py    # 第 0 代 62 行单步生成基线脚本 H0
├── data/
│   ├── generators/          # 100 题原创 Python 合成与多缺陷调试任务生成器
│   ├── build_benchmark.py   # 构建并金标校验 AlgoDebug-Bench（70 题）
│   ├── build_hard_benchmark.py # 构建并金标校验 AlgoDebug-Hard（30 题）
│   └── tasks/               # 严格隔离的 evo / val / test_id / test_ood / test_hard JSONL 文件
├── scripts/
│   ├── run_evolution.py     # 主进化、三组消融与因果干预运行脚本
│   ├── evaluate_final.py    # 标准留出集（n=40）统一评测与统计检验
│   ├── evaluate_hard_and_relaxed.py # 难题留出集（n=30）与放松惩罚因果干预评测
│   ├── gen_v4_survey_figs.py / gen_v4_survey_fig_s3.py # 3 张综述矢量中文插图脚本
│   └── gen_v4_fig1.py / gen_v4_fig23.py / gen_v4_fig45.py # 5 张实验矢量中文插图脚本
├── tests/test_core.py       # 6 项核心安全门控、防奖励黑客、预算封顶、沙箱超时与回滚单元测试
├── runs/                    # 全部 6 组运行逐代代码快照、diff.patch、谱系档案与留出评测 JSON 日志
└── report/                  # 中文 LaTeX 完整报告源码（main.tex、refs.bib、sections/、figures/ 与 main.pdf）
```

---

## 快速复现指南

### 1. 安装依赖并运行核心单元测试（无需 API）
```powershell
pip install -r requirements.txt
pytest tests/test_core.py -v
```

### 2. 重建并金标校验 100 题双难度基准（无需 API）
```powershell
python data/build_benchmark.py
python data/build_hard_benchmark.py
```

### 3. 零 API 费用重绘全部 8 张中文化矢量插图（基于 `runs/` 真实日志）
```powershell
python scripts/gen_v4_survey_figs.py
python scripts/gen_v4_survey_fig_s3.py
python scripts/gen_v4_fig1.py
python scripts/gen_v4_fig23.py
python scripts/gen_v4_fig45.py
```

### 4. 重跑完整进化、消融与留出评测（需配置 API 环境变量）
配置兼容 OpenAI 接口的环境变量 `EVA_LLM_A_API_KEY` 与 `EVA_LLM_A_MODEL`（默认 `deepseek-flash`）：
```powershell
python scripts/run_evolution.py --variant full --seed 42 --generations 6 --candidates 2
python scripts/evaluate_final.py
python scripts/evaluate_hard_and_relaxed.py
```

### 5. 编译中文 LaTeX 报告
```powershell
cd report
xelatex main.tex
bibtex main
xelatex main.tex
xelatex main.tex
```
