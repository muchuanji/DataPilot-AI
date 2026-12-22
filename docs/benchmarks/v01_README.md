# DataPilot AI | 智能数据分析工作台

一个面向业务分析场景的可验证 LLM Agent 项目：用户上传 CSV、用自然语言提出问题，系统将需求转化为受控的 SQL 或统计工具调用，返回带证据编号、可复核计算结果和图表的分析报告。

**当前版本：v0.1.0**（2026-12-22），可独立运行的本地 MVP，不是生产环境 SaaS。项目包含真实的 OpenAI-compatible Tool Calling 模型接口和无需 API 密钥的离线规则演示。离线规则演示并非大模型，不能自由理解任意问题。

## 1. 快速启动（Windows）

安装 Python 3.11 或 3.12，解压项目，再双击 `start_windows.bat`（首次需要安装依赖）。也可在项目根目录的 PowerShell 中执行：

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn datapilot.app:app --host 127.0.0.1 --port 8000
```

在浏览器打开 **http://127.0.0.1:8000**。无需 API Key 即可体验已内置的合成电商数据，并可上传 CSV（UTF-8 格式）。

macOS/Linux：

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m uvicorn datapilot.app:app --host 127.0.0.1 --port 8000
```

打开 http://127.0.0.1:8000/docs 可以查看并调用 FastAPI 的接口文档。

## 2. 接入真实 LLM Agent

使用支持 OpenAI-compatible Chat Completions **及原生 Tool Calling** 的模型服务。启动服务前设置环境变量，替换为自己实际申请的 API 密钥和可用模型名称：

```powershell
$env:LLM_API_KEY="你的密钥"
$env:LLM_MODEL="你的模型名称"
$env:LLM_BASE_URL="https://api.openai.com/v1"
.\.venv\Scripts\python.exe -m uvicorn datapilot.app:app --host 127.0.0.1 --port 8000
```

Linux/macOS 对应使用 `export LLM_API_KEY=...`、`export LLM_MODEL=...` 和 `export LLM_BASE_URL=...`。环境变量必须在启动进程前设置；`.env.example` 仅作为配置参考，不会自动加载。

在网页右上角选择 **LLM Agent**，可提出超出离线模板的自然语言问题，例如：

- 2026 年上半年各渠道的月均收入和平均利润率是多少？
- 计算各城市的客单价、客户数和复购客户比例。
- 统计 2026 年 10 月各渠道的销售额占比，比较 11 月变化。

隐私注意：LLM 模式可能把数据列信息、统计结果、SQL 和查询结果发送到你指定的模型服务。仅使用合成数据或已获授权的非敏感数据。离线模式不调用外部模型服务。不要把 API Key 保存入 Git 或提交到简历。

## 3. 离线演示与案例

示例数据由固定随机种子生成，共 **3,745 条订单、11 个字段、12 个月**，包括订单、日期、客户标识、品类、渠道、城市、数量、单价、折扣、销售额和利润。它不是任何真实企业的数据，生成脚本见 `data/generate.py`。

| 示例问题 | 工具 | 可复核产出 |
|---|---|---|
| 2026 年 11 月销售额为何下降？按品类拆解变化 | SQL ×2 | 月度汇总、LAG 环比、品类变化 |
| 分析月度销售额趋势 | SQL | 12 个月的销售额与订单量 |
| 各品类收入与利润对比 | SQL | 分品类汇总、降序排列 |
| 折扣与销售额的相关性 | Pearson | 相关系数、p 值、样本量 |
| 线上直营和电商平台平均订单金额是否有显著差异 | Welch t-test | 两组均值、样本量、统计量、p 值 |
| revenue 描述统计 | 描述统计 | 均值、中位数、四分位数、IQR 异常候选 |

月度案例经实际计算：10 月销售额 ¥118,031.00，11 月 ¥79,502.29，环比 **−32.64%**；订单量由 410 变为 285。这仅是合成数据中的描述性事实，不能用于推断真实市场变化，更不能证明因果。

## 4. 架构与技术栈

```mermaid
flowchart TD
  U[用户输入问题和 CSV] --> A[FastAPI]
  A --> P[数据类型识别与数据质量检测]
  P --> M{分析模式}
  M -->|离线模板| R[规则路由]
  M -->|LLM Agent| L[工具选择与参数生成]
  L --> C[受控工具运行器]
  R --> C
  C --> S[SQLite 只读 SQL]
  C --> T[SciPy / Pandas 统计分析]
  S --> E[证据与工具执行记录]
  T --> E
  E -->|LLM 模式| L
  E --> O[报告和自动图表]
```

- **后端：** Python、FastAPI、Pydantic、Uvicorn
- **SQL：** SQLite、CTE、窗口函数、数据聚合
- **数据科学：** Pandas、NumPy、SciPy、描述性统计、Pearson、Welch t 检验
- **AI：** Chat Completions Tool Calling、工具路由、受控 Agent 多轮执行、证据编号
- **前端：** HTML、CSS、JavaScript（无额外 Node 构建依赖）
- **工程：** Docker、环境变量配置、单元测试、API 测试

重点设计：

1. **模型不直接执行任意 Python。** 所有数据计算均交由固定、可审计的工具执行。
2. SQL 限制为 SELECT/WITH，另有 SQLite query_only 和 authorizer 双层保护；禁止写表、读取 SQLite 系统表、加载扩展和递归 CTE；限制运行时间、指令数、返回行数。
3. 每次请求有独立内存数据库，不持久化用户 CSV；限制输入体积、行列数量和工具调用轮数。
4. 输出证据包含实际 SQL、统计工具参数、真实结果和证据编号。模型最终引用需存在于此次工具执行记录，但**引用存在不代表每一句模型解释都自动通过事实验证**。
5. 离线模式明确区分于 LLM 模式，未知意图不随意编造查询或结论。

## 5. 测试和当前限制

```bash
python -m unittest discover -s tests -v
```

21 项测试覆盖：
- CSV 字段规范化、数据质量、空数据处理
- SQL 只读拦截、CTE、结果上限、系统表及扩展禁用
- 独立 Pandas 对照月度聚合、环比及品类变化，统计基础验证
- 模拟 LLM Tool Calling 的完整交互、未配置模型处理
- FastAPI 页面响应、数据上传 API、分析 API

在 Python 3.12 环境中已实际运行以上测试。真实付费模型需要使用自己的密钥联调；目前未调用外部模型服务，也未完成浏览器视觉验收（当前环境的 Chromium 可执行文件缺失）。前端 JS 已进行语法检查，API 交互使用 FastAPI TestClient 验证。Dockerfile 已提供但未构建镜像。

MVP 当前不具备账户系统、共享数据库持久化、并发隔离与生产级限流、完整 SQL 语义验证、可靠的自动事实核查或复杂交互图表。未针对互联网公开部署做安全审计。建议仅本地演示。

Docker 本地演示：

```bash
docker build -t datapilot-ai .
docker run --rm -p 127.0.0.1:8000:8000 datapilot-ai
```

## 6. 项目文件

```text
DataPilot_AI/
├── datapilot/
│   ├── app.py               # FastAPI endpoints
│   ├── agent.py             # LLM Tool Calling + rule-based demo
│   ├── data.py              # Dataset, SQL guard, statistics
│   └── static/              # Browser UI
├── data/
│   ├── generate.py          # Reproducible synthetic dataset
│   └── orders.csv
├── tests/test_datapilot.py
├── docs/INTERVIEW.md
├── Dockerfile
├── requirements.txt
└── start_windows.bat
```

## 7. 接下来怎样将它变成自己的校招项目

先在本机跑通，然后亲自理解 `data.py` 的 SQL 执行保护、`agent.py` 的工具调用循环以及统计检验，接入真实模型，记录一批问题在不同模型或提示词下的成功率。切勿将尚未验证的真实模型性能、生产部署效果或团队经历写入简历。下一阶段建议增加模型生成 SQL 的准确率评测、真实失败案例与错误修复回路，进一步体现数据科学与 AI 工程能力。
