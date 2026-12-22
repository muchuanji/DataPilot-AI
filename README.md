# DataPilot AI

**An evidence-backed data analysis agent for CSV datasets.**

[中文文档](README.zh-CN.md) · [Benchmark results](docs/benchmarks/README.md) · [Architecture (EN)](docs/ARCHITECTURE.md) · [技术架构（中文）](docs/ARCHITECTURE.zh-CN.md)

DataPilot AI is a local prototype that answers natural-language business questions through constrained SQL and statistical tool calling. The model plans the analysis and interprets results; SQLite and SciPy perform the actual calculations. Users can inspect query statements, calculation evidence, charts and verification records rather than relying on an unsupported narrative.

## Features

- Upload a UTF-8 CSV or explore 3,745 reproducible synthetic retail orders (11 fields).
- Query data in natural language: totals, rankings, period changes, group comparisons and more.
- Use SQL, descriptive statistics, Pearson correlation and Welch's t-test through a bounded tool-calling loop.
- Protect data with read-only SQLite authorization, function restrictions, execution and output limits.
- Verify structured numerical claims against returned evidence cells; discard invalid claims and distinguish qualitative model interpretation from calculated facts.
- Inspect results, select chart metrics, and review tool execution traces and recovery attempts.

## Measured results

A live DeepSeek Flash run on December 22, 2026 evaluated the v0.2 agent with 20 synthetic-data questions (15 order-data tasks and five unfamiliar CSV scenarios). Prompts did not dictate SQL aliases or exact tool names, though some questions specified the statistical method.

| Metric | Observed result |
|---|---:|
| Tool-evidence benchmark | **20/20 (100%)** |
| Mean end-to-end request latency | **2.89 s** |
| Original / unfamiliar dataset cases | 15/15 / 5/5 |
| Successful tool calls | 27/27 |
| SQL guard checks | 7/7 |
| Final accepted / rejected structured numerical references | 80 / 3 |
| Report repair attempts | 1 |

These are results for one finite benchmark, **not** a claim of general model accuracy or full natural-language factuality. The benchmark matches tool evidence to independent Pandas/SciPy reference results. The [raw run](docs/benchmarks/v02_blind_results.json), [per-case CSV](docs/benchmarks/v02_blind_summary.csv), [evaluation methodology](docs/benchmarks/README.md) and offline regrading script are included.

## Quick start

Prerequisite: **Python 3.12**. For Windows, double-click `start_windows.bat` for rule-based offline examples, or `start_deepseek.bat` to run the LLM agent with a DeepSeek API key. Enter the key locally when prompted (input hidden, not saved to disk).

For macOS/Linux:

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python start_deepseek.py
```

Open **http://127.0.0.1:8000**. For offline mode without a key:

```bash
python -m uvicorn datapilot.app:app --host 127.0.0.1 --port 8000
```

The interface and built-in dataset are primarily Chinese. Try:
- 各城市的整体利润率是多少？从高到低排列。
- 每个月销售额比上个月增长或下降了百分之多少？
- 线上直营与电商平台平均订单金额是否存在显著差异？使用 Welch t 检验。

API documentation is available at `/docs` while the server runs. LLM calls cost money; offline mode is deterministic and is not an LLM. Uploaded data schema and returned tool evidence may be transmitted to the provider, so use only authorized non-sensitive data.

## Architecture

```mermaid
flowchart TD
    A["Question + CSV"] --> B["FastAPI + data profiling"]
    B --> C["LLM tool selection"]
    C --> D["Parameter and SQL restrictions"]
    D --> E["SQLite / Pandas / SciPy"]
    E -->|Tool results or bounded error feedback| C
    E --> F["Structured evidence"]
    C --> G["Proposed claims + interpretation"]
    G --> H["Evidence-cell validation"]
    F --> H
    H --> I["Report + charts + execution trace"]
```

**Stack:** Python, FastAPI, SQLite, Pandas, NumPy, SciPy, DeepSeek tool calling, HTML/CSS/JavaScript. Docker configuration is provided for a local demo; its image has not been built in the validation environment.

## Reproduce and test

[GitHub Actions](https://github.com/muchuanji/DataPilot-AI/actions) runs the offline checks on each push. Use Node.js 22 (CI version) for the DOM test. No API key or paid calls needed:

```bash
python -m unittest discover -s tests -v
node tests/test_frontend.js
python benchmark_v02.py --self-test
python verify_benchmark.py
```

The Python suite covers 37 offline tests using local calculations and mocked LLM responses. The JavaScript suite validates DOM rendering logic rather than browser visual output. Regrading the saved benchmark regenerates references locally but does **not** rerun the live model.

With the LLM server running, rerun the 20-case benchmark at your own API expense:

```bash
python benchmark_v02.py --suite blind
```

Use `--limit 1` for a smaller smoke test. See the evaluation methodology for scoring and limitations.

## Repository map

```text
datapilot/
  app.py              FastAPI endpoints
  agent.py            Tool dispatch, model loop, error feedback
  data.py             CSV loading, read-only SQL and statistics
  report.py           Evidence verification and chart selection
  static/             Web workbench
data/                 Synthetic orders and deterministic generator
tests/                Python and frontend tests
docs/benchmarks/      Historical raw results and methodology
benchmark_datapilot.py  v0.1 guided baseline evaluator
benchmark_v02.py       v0.2 guided and blind evaluation
verify_benchmark.py    Offline regrading of saved evidence
```

## Limitations

- Matching evidence cells does not validate the semantic correctness of SQL, the selected cell, or qualitative conclusions.
- The synthetic evaluation is small and non-representative; accuracy and latency may change with model versions, prompts, network and data.
- The local prototype does not provide authentication, multi-tenant isolation or a production security audit. Bind it to localhost.
- The project was developed with AI coding assistance; the included benchmark was run on the user's local machine and regraded against independent reference implementations.
