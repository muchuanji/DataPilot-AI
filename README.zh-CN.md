# DataPilot AI｜智能数据分析 Agent

[English README](README.md) · [评测记录](docs/benchmarks/README.md) · [技术架构（中文）](docs/ARCHITECTURE.zh-CN.md) · [Architecture (EN)](docs/ARCHITECTURE.md)

DataPilot AI 是一个面向 CSV 数据的本地自然语言数据分析工作台。模型负责选择 SQL 与统计工具、组织分析过程；SQLite、Pandas 和 SciPy 执行实际计算，后端展示可复核的证据、图表、报告与工具调用记录。

## 核心能力

- CSV 上传、数据质量检查与数据预览。
- 自然语言转 SQL：聚合、分组、排名、环比、窗口函数等。
- Tool Calling：描述统计、Pearson 相关分析、Welch t 检验与 SQL 查询。
- SQL 只读授权、函数限制、执行及返回行数限制、工具错误反馈与有限重试。
- 将模型的结构化数字引用与真实证据单元格匹配；不合格引用不展示，模型定性解释单独标注需核查。
- 按证据生成表格、指标可切换图表及统计展示。

## 真实评测

2026 年 12 月 22 日，用户本机使用 DeepSeek Flash 执行 v0.2 的 20 道合成数据盲测：15 道订单数据问题与 5 道不同 CSV 结构的问题。不指定 SQL 别名和确切工具名，部分统计题仍指定方法。

| 指标 | 本次观测结果 |
|---|---:|
| 工具证据匹配率 | **20/20（100%）** |
| 平均端到端耗时 | **2.89 秒** |
| 工具调用成功 | 27/27 |
| SQL 守卫测试 | 7/7 |
| 通过 / 被拒绝的结构化数值引用 | 80 / 3 |
| 报告修复尝试 | 1 |

原始 JSON、逐题 CSV 和离线复核脚本均已保留。指标仅反映这组测试的工具证据匹配情况，不能代表任意真实数据上的表现，也不代表全篇报告事实正确。

## 如何运行

### Windows

1. 安装 Python 3.12，下载或克隆仓库。
2. 双击 `start_windows.bat` 运行无需 API Key 的离线规则示例，或双击 `start_deepseek.bat` 启用真实 LLM。
3. 若使用 DeepSeek，按提示输入本人 API Key（输入隐藏，不写入项目文件）。
4. 打开 http://127.0.0.1:8000。

### Linux / macOS

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python start_deepseek.py
```

若不使用模型，可执行 `python -m uvicorn datapilot.app:app --host 127.0.0.1 --port 8000`。接口文档位于 `/docs`。

### 示例问题

- 按城市统计整体利润率并从高到低排序。
- 每个月的销售额环比变化是多少？
- 线上直营与电商平台的平均订单金额有显著差异吗？使用 Welch t 检验。

## 系统架构

```mermaid
flowchart TD
    A["自然语言问题 + CSV"] --> B["FastAPI 数据画像"]
    B --> C["LLM 选择工具"]
    C --> D["参数验证与 SQL 只读约束"]
    D --> E["SQLite / Pandas / SciPy 计算"]
    E -->|工具结果或有限错误反馈| C
    E --> F["结构化证据"]
    C --> G["数值引用与定性解释"]
    F --> H["后端证据单元格校验"]
    G --> H
    H --> I["可复核报告、图表与执行记录"]
```

**技术栈：** Python、FastAPI、SQLite、Pandas、NumPy、SciPy、DeepSeek Tool Calling、HTML/CSS/JavaScript。具体设计见[中文版技术文档](docs/ARCHITECTURE.zh-CN.md)。

## 工程验证

[GitHub Actions](https://github.com/muchuanji/DataPilot-AI/actions) 在推送代码时运行离线自动化检查；前端 DOM 测试需 Node.js（CI 使用 22）。

```bash
python -m unittest discover -s tests -v
node tests/test_frontend.js
python benchmark_v02.py --self-test
python verify_benchmark.py
```

以上命令不调用付费 API。若要重新真实运行盲测，先启动 LLM 服务，再执行 `python benchmark_v02.py --suite blind`（产生模型费用），或在 Windows 双击 `run_blind_benchmark.bat`。

架构、模块说明及目录见 [主 README](README.md) 和 [中文版技术文档](docs/ARCHITECTURE.zh-CN.md)。评测细节见 [benchmarks](docs/benchmarks/README.md)。

## 使用边界

- 合成数据仅用于展示与测试，不是真实企业经营数据。
- 数字引用的正确不保证 SQL 业务语义或模型定性结论正确。
- 模型调用产生费用；仅上传经授权的非敏感数据，字段和工具返回结果可能发送至模型服务。
- 当前版本是本机原型，未做生产安全审计，不要直接开放为公网服务。
- 项目采用 AI 辅助开发；真实评测由用户在本机运行，随后独立重算参考结果核对。
