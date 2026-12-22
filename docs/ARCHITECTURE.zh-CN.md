# DataPilot AI 技术文档

[English architecture](ARCHITECTURE.md) · [中文项目介绍](../README.zh-CN.md) · [评测设计](benchmarks/README.md)

## 1. 设计目标

将自然语言业务问题转换为可执行、可复核的数据分析，而不是让大模型直接猜测数值。系统采用固定工具注册表执行 SQL 和统计运算，并为实际调度的工具记录输入、计算证据或错误。

这是本地单用户原型，未实现生产级鉴权、多租户隔离、持久化任务管理或全面事实核查。

## 2. 系统模块

| 模块 | 文件 | 职责 |
|---|---|---|
| HTTP 服务 | `datapilot/app.py` | FastAPI 路由、Pydantic 请求结构、业务异常转换 |
| 数据层 | `datapilot/data.py` | CSV 解析、字段规范化、数据画像、SQLite 只读 SQL、统计计算 |
| Agent 层 | `datapilot/agent.py` | 工具定义、LLM 请求、工具循环、错误反馈、受限修复 |
| 报告层 | `datapilot/report.py` | 结构化引用校验、证据表格、图表字段选择 |
| 界面 | `datapilot/static/` | 问题输入、CSV 上传、报告、图表、证据与调用记录 |
| 评测层 | `benchmark_datapilot.py`、`benchmark_v02.py`、`verify_benchmark.py` | 独立参考结果、盲测、保存结果离线复核 |
| 测试层 | `tests/` | Python 单元/模拟集成测试与前端 DOM 逻辑测试 |

## 3. Agent 调用流程

```mermaid
sequenceDiagram
    participant U as 用户界面
    participant A as FastAPI 后端
    participant M as DeepSeek
    participant T as 固定分析工具
    participant V as 报告校验器
    U->>A: 问题 + CSV + 模式
    A->>M: 问题、字段画像、工具定义
    loop 有界模型与工具调用
        M->>A: 工具名称 + JSON 参数
        A->>T: 校验参数后执行
        T-->>A: 计算证据或错误
        A-->>M: 调用结果或纠错提示
    end
    M-->>A: 结构化数值引用和解读
    A->>V: 真实证据 + 模型引用
    V-->>A: 校验结果
    A-->>U: 报告、图表、证据及 trace
```

每个成功调用生成证据 ID（如 E1），调度器捕获的工具错误则保留在 trace。模型只可要求执行注册表内的工具，不拥有任意 Python 执行能力。最终报告中的数据表由真实工具证据生成；无法核对的数字引用被拒绝，定性分析另行标注。离线模式不请求 LLM，而是执行预设规则，因此仅支持有限示例意图。

## 4. 工具接口

| 工具 | JSON 参数 | 主要返回值 |
|---|---|---|
| `run_sql` | `sql` | SQL 结果列、结果行、原始 SQL、截断标志 |
| `describe_column` | `column` | 均值、中位数、样本标准差、四分位数、IQR 异常候选等 |
| `correlation` | `x`, `y` | Pearson r、p 值、有效样本量、r² |
| `welch_test` | `value`, `group`, `a`, `b` | 两组样本量及均值、均值差、t、p、自由度、95% CI |

SQL 示例（工具参数中的 sql 字符串）：

```sql
SELECT city,
       ROUND(SUM(profit) * 100.0 / NULLIF(SUM(revenue), 0), 2) AS profit_margin_pct
FROM dataset
GROUP BY city
ORDER BY profit_margin_pct DESC
```

此处通过 NULLIF 防止分母为零，利润率为总体利润除以总体销售额，并非逐订单利润率的简单平均。统计检验的显著性也不能直接推出因果关系或实际业务影响。

## 5. SQL 安全与资源控制

- CSV 转入每次查询新建的内存 SQLite 数据库，表名为 `dataset`。
- 仅允许 SELECT 或 WITH 开头且不超过 15,000 字符的语句；SQLite `query_only` 与 authorizer 进一步限制数据库访问。
- authorizer 只允许授权的读取操作和函数白名单；禁止系统表读取、写操作、加载扩展以及递归 CTE。瞬态 CTE 的兼容例外仅覆盖 SQLite 生成的合成读取，真实底层表仍需授权。
- SQL progress handler 每 1,000 条 SQLite VM 指令检查一次；检查次数超过 3,000 或观察到执行时间超过 3 秒时中断。返回最多 100 行并标记截断。
- 最大 CSV 2,000,000 UTF-8 字节、50,000 行、80 列；问题最大 2,000 字符。
- 每次分析最多 6 轮模型 completion、8 次记录的工具调用；单次模型 HTTP 请求超时为 35 秒。不重复相同失败参数；报告最多尝试一次修复，且受剩余轮数限制。

上述限制是原型的多层防御，不是完整沙箱或生产服务的安全保证。SQL 的三秒检查限制也不代表整个模型请求三秒内完成。

## 6. 数值引用校验

模型提交一个结构化引用（以下是格式示例，不是新评测成绩）：

```json
{
  "evidence_id": "E1",
  "row": 0,
  "column": "total_revenue",
  "value": 3397.86
}
```

服务端通过证据 ID、从零开始的 SQL 行号和真实列名定位原始单元格；统计工具引用则直接使用数值结果键，不要求行号。检查引用是否存在、列名是否唯一、行号是否有效、值是否为有限数值。整数要求完全相等，浮点数采用绝对容差（普通数值 0.00500001；p 值、Pearson r、t、r² 为 1e-8）及相对容差 1e-10。最终展示真实证据中的值而非模型写出的近似值。

该机制验证**引用位置和值的一致性**，并不证明 SQL 业务语义正确、模型选对了指标、数据定义恰当，或定性结论符合事实。

## 7. HTTP API 与复现

启动应用后打开 [本机 Swagger UI](http://127.0.0.1:8000/docs)。

| 方法 | 路径 | 功能 |
|---|---|---|
| GET | `/` | 工作台 |
| GET | `/api/health` | 状态、版本与 LLM 配置状态 |
| POST | `/api/profile` | 行数、字段类型、缺失/重复、数值摘要和预览 |
| POST | `/api/analyze` | 返回 mode、report、trace、evidence、verification、chart |

在 Swagger 的 `POST /api/analyze` 上执行以下请求，无需 API Key、不产生模型费用：

```json
{
  "question": "2026 年 11 月销售额为何下降？按品类拆解变化。",
  "use_llm": false,
  "csv_text": null
}
```

`csv_text` 可省略或置空以使用内置合成订单；上传 CSV 时传入文本内容。业务输入错误返回 HTTP 400；请求结构不合法可能返回 HTTP 422；模型服务请求失败返回 HTTP 502。

## 8. 测试与评测

Python 测试覆盖本地数据计算、API、SQL 守卫、Agent 模拟工具调用、引用校验等。JavaScript 测试覆盖 DOM 渲染逻辑，不是实际浏览器的视觉验收。

```bash
python -m unittest discover -s tests -v
node tests/test_frontend.js
python benchmark_v02.py --self-test
python verify_benchmark.py
```

真实 LLM 评测使用 15 道订单问题和 5 道不同 CSV 结构题，对照独立生成的 Pandas/SciPy 参考结果。原始数据、参考答案与模型证据、逐题得分及耗时均可查看：[评测说明](benchmarks/README.md)、[逐题 CSV](benchmarks/v02_blind_summary.csv)、[真实运行 JSON](benchmarks/v02_blind_results.json)。

2026 年 12 月 22 日实际记录为 20/20 工具证据匹配，平均端到端请求 2.89 秒；有限测试范围不代表报告事实准确率或通用模型能力。首次 CI 结果及之后测试见 [GitHub Actions](https://github.com/muchuanji/DataPilot-AI/actions)。

## 9. 隐私与部署边界

内置数据为固定随机种子生成的合成数据。LLM 模式会向模型提供商发送字段画像及工具结果，因此本地部署不代表所有数据都留在本机；只使用经授权的非敏感数据。API Key 通过交互输入或进程环境变量配置，不写入仓库。仅绑定回环地址用于演示，不直接公开为网络服务。Docker 文件仅提供配置，本次未验证镜像实际构建。

项目采用 AI 辅助开发。面试中应如实说明协作范围，并能够自行解释工具调用、SQL 授权、统计方法、评测设计和不足。
