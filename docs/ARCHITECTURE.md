# Architecture and engineering decisions

## Request lifecycle

1. **FastAPI** (`datapilot/app.py`) receives the question and optional CSV. `/api/profile` provides dataset quality and preview; `/api/analyze` returns the report, evidence, trace, verification and chart.
2. **Data layer** (`datapilot/data.py`) parses and normalizes column names, limits the upload (2 MB, up to 50,000 rows and 80 columns), and computes a profile.
3. **Agent** (`datapilot/agent.py`) provides schema metadata and the question to the model. The model chooses one of the four tool schemas. Backend validates required arguments before invoking a fixed handler.
4. **Execution**: SQL runs against an in-memory SQLite table named `dataset`; Pandas and SciPy handle numeric tools. The backend records successful evidence with stable per-run IDs and stores errors in the trace. Error feedback can help the model revise a query.
5. **Report** (`datapilot/report.py`) parses a final structured response. The model may reference a concrete tool output using evidence ID, zero-based SQL row index and column (or statistic key). The backend checks the proposed value with exact integer comparison or bounded float tolerance and emits the actual evidence value. Missing/invalid references are rejected.
6. **Display** (`datapilot/static/`): the original evidence produces tables and charts. Model interpretation is labeled as qualitative and unverified. The frontend uses text-safe DOM construction, supports switching metrics, and exposes execution records.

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

## Verification versus factuality

Example structured SQL claim:

```json
{"evidence_id": "E1", "row": 0, "column": "total_revenue", "value": 3397.86}
```

The backend checks that the evidence and referenced row/column exist, that they identify a numeric cell, and that the claimed value matches the tool result within tolerance. It does not prove that the model selected the user's intended metric, that the SQL's business definition was right, or that the prose describes the numeric result correctly. This distinction is essential when reviewing the benchmark.

## Data and security

- The included CSV is deterministic synthetic data created with a fixed random seed.
- The API key is obtained interactively or via environment variables; it is not committed.
- Data profiling metadata and tool results are sent to the configured model provider in LLM mode. Local execution does not mean that all data remains local.
- No production authentication, authorization across users, persistence, or public deployment is provided. Run on loopback only.
