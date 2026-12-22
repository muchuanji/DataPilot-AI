# Architecture and engineering decisions

[中文技术文档](ARCHITECTURE.zh-CN.md) · [Project README](../README.md)

## Request lifecycle

1. **FastAPI** (`datapilot/app.py`) receives the question and optional CSV. `/api/profile` provides dataset quality and preview; `/api/analyze` returns the report, evidence, trace, verification and chart.
2. **Data layer** (`datapilot/data.py`) parses and normalizes column names, limits the upload (2 MB, up to 50,000 rows and 80 columns), and computes a profile.
3. **Agent** (`datapilot/agent.py`) provides schema metadata and the question to the model. The model chooses one of the four tool schemas. Backend validates required arguments before invoking a fixed handler.
4. **Execution**: SQL runs against an in-memory SQLite table named `dataset`; Pandas and SciPy handle numeric tools. The backend records successful evidence with stable per-run IDs and stores errors in the trace. Error feedback can help the model revise a query.
5. **Report** (`datapilot/report.py`) parses a final structured response. The model may reference a concrete tool output using evidence ID, zero-based SQL row index and column (or statistic key). The backend checks the proposed value with exact integer comparison or bounded float tolerance and emits the actual evidence value. Missing/invalid references are rejected.
6. **Display** (`datapilot/static/`): the original evidence produces tables and charts. Model interpretation is labeled as qualitative and unverified. The frontend uses text-safe DOM construction, supports switching metrics, and exposes execution records.

## HTTP API

The local server binds to `127.0.0.1:8000`. FastAPI exposes an interactive OpenAPI console at `/docs`.

| Method | Path | Request | Response |
|---|---|---|---|
| GET | `/` | — | Workbench UI |
| GET | `/api/health` | — | Status, app version, model configuration flag |
| POST | `/api/profile` | `{"csv_text": null}` | Row count, column profiling, duplicate count, missing cells, up to six preview rows |
| POST | `/api/analyze` | Question, optional CSV text, `use_llm` flag | Mode, report, trace, evidence, verification and chart |

A null or omitted CSV uses the synthetic order dataset. A minimal offline API request (no key, no provider charge):

```json
{
  "question": "2026 年 11 月销售额为何下降？按品类拆解变化。",
  "use_llm": false,
  "csv_text": null
}
```

Post this JSON to `/api/analyze` via the OpenAPI console. Valid JSON that fails input/business validation receives HTTP 400; malformed or schema-invalid requests can receive FastAPI HTTP 422. Provider request failures receive HTTP 502. Rule-based offline analysis only covers supported example intents.

### Control and execution flow

```mermaid
sequenceDiagram
    participant U as Browser
    participant A as FastAPI
    participant M as LLM
    participant T as Fixed tools
    participant V as Report verifier
    U->>A: POST /api/analyze
    A->>M: Question + dataset profile + tool schemas
    loop Bounded model rounds and tool execution
        M->>A: Tool name and JSON arguments
        A->>T: Validate and execute
        T-->>A: Evidence or error
        A-->>M: Tool result / correction feedback
    end
    M-->>A: Final structured claims
    A->>V: Claims + actual evidence
    V-->>A: Accepted references and repair status
    A-->>U: Report + chart + trace + verification
```

The diagram illustrates LLM mode; offline mode bypasses the model and uses predefined rules.

## Tool contract

| Tool | Arguments | Output |
|---|---|---|
| `run_sql` | SQL SELECT / WITH string | column names, rows, truncation marker |
| `describe_column` | numeric column | summary, quartiles and IQR candidates |
| `correlation` | x, y | Pearson r, p-value, n, r² |
| `welch_test` | value, group, a, b | group means/counts, t, p, difference, degrees of freedom, 95% CI |

## Why fixed tools?

A model should not invent numerical outputs or execute arbitrary Python. A small tool registry exposes only predefined functions with validated parameters. SQL is constrained using SQLite `query_only`, authorizer policy, function restrictions, execution budget and row limits. It does not allow writes, system-table reads or loading extensions. These are defense-in-depth mechanisms, not a production sandbox/security guarantee.

The agent limits model completion rounds to six and recorded tool calls to eight, rejects repeated identical failed parameters, and permits at most one report-repair attempt within the completion budget.

## Resource bounds and failure handling

| Boundary | Implemented control |
|---|---|
| Input | CSV up to 2,000,000 UTF-8 bytes, 50,000 rows and 80 columns; maximum question length 2,000 characters |
| SQL | SELECT/WITH only, maximum 15,000 characters; read-only authorization; deny recursive CTEs |
| SQL results | Return at most 100 rows, include truncation marker |
| SQL progress guard | Checked every 1,000 SQLite VM instructions; interrupt after more than 3,000 checks or more than 3 seconds observed at a check |
| Model | Up to six completion rounds; 35-second HTTP request timeout per completion; at most eight recorded tool calls |
| Report | At most one repair attempt within the remaining completion budget |

These are local safeguards, not a guarantee of a three-second end-to-end request deadline or a production denial-of-service defense.

## Verification versus factuality

Example structured SQL claim:

```json
{"evidence_id": "E1", "row": 0, "column": "total_revenue", "value": 3397.86}
```

The backend checks that the evidence and referenced row/column exist, that they identify a numeric cell, and that the claimed value matches the tool result within tolerance. It does not prove that the model selected the user's intended metric, that the SQL's business definition was right, or that the prose describes the numeric result correctly. This distinction is essential when reviewing the benchmark.

For floats, the verifier allows an absolute tolerance of 0.00500001 for ordinary values, or 1e-8 for p-values, Pearson r, t statistics and r², with relative tolerance 1e-10. Integer results must match exactly. The verified output is the value from the tool, not the model's approximate value. It rejects non-finite values, missing evidence, ambiguous SQL column names and out-of-range row references.

## Data and security

- The included CSV is deterministic synthetic data created with a fixed random seed.
- The API key is obtained interactively or via environment variables; it is not committed.
- Data profiling metadata and tool results are sent to the configured model provider in LLM mode. Local execution does not mean that all data remains local.
- No production authentication, authorization across users, persistence, or public deployment is provided. Run on loopback only.
