# Benchmark evidence and methodology

## v0.2 observed live run — December 22, 2026

The recorded run used the local DataPilot AI server configured with DeepSeek Flash. It used only synthetic data.

- [Full v0.2 JSON run](v02_blind_results.json): requests, expected values, tool evidence, traces, chart specs, reports, and verification records.
- [Per-case CSV](v02_blind_summary.csv): outcome, latency and question.
- [v0.1 historical baseline](v01_guided_results.json): earlier guided evaluation; different scoring conditions, not a controlled head-to-head comparison.

### Evaluation design

| Cases | Focus |
|---|---|
| Q01–Q12 | SQL: aggregates, grouping, sorting, distinct customers, repeated purchases, rankings, monthly changes, ratio and filtering |
| Q13–Q15 | Pearson correlation, descriptive statistics / IQR, Welch two-sample t-test |
| C01–C05 | Small unfamiliar schemas: inventory, missing ratings, zero denominators / negative changes, correlation, unequal-variance group comparison |

The evaluator constructs reference results with independent Pandas and SciPy code. A blind SQL case passes if at least one successful SQL evidence table has the required number of rows and distinct matching reference column vectors in the requested row order; aliases and extra result columns are permitted. Statistical cases require tool and argument matching and compare the reference statistics within the script's tolerances. A correct evidence item is sufficient even if other items are incomplete or wrong. This checks a finite set of outputs, not general SQL semantics.

The 20 cases are called “blind” because the live model receives natural-language questions and dataset context, not the expected outputs or prescribed SQL aliases/tool names. The cases are public and designed with knowledge of the application; they are not an independently held-out test set or proof against overfitting.

### Results

| Measure | Value |
|---|---:|
| Cases passing | 20/20 |
| SQL evidence cases | 15/15 |
| Statistical evidence cases | 5/5 |
| Mean request latency | 2.89145 s |
| Successful tools | 27/27 |
| SQL guard checks | 7/7 |
| Final report accepted references | 80 |
| Final report rejected references | 3 |
| Repair attempts | 1 |
| Discarded draft references during repairs | 3 |

Latency is measured around each local HTTP analysis request and includes the model round trips and backend execution, not first-time installation or human interaction. The SQL guard suite includes six forbidden queries and one allowed query.

### Example: Q09 top five customers

The correct tool returned all five customer rows, matching the independent reference results. The report verifier accepted three structured references, rejected three final references, and attempted one bounded repair (three additional draft references were discarded). The full tool table remained visible. Some model-written qualitative statements were not substantiated; for example, the description that adjacent sales differences keep narrowing is inconsistent with the actual gaps. **The grader did not measure that narrative error.**

This example demonstrates both the value and the boundary of numerical reference validation.

### Reproducibility

From the repository root after installing requirements:

```bash
python verify_benchmark.py
python benchmark_v02.py --self-test
```

The first command recomputes reference outputs from the included data and regrades the saved evidence; neither command contacts the model. To repeat the actual live experiment, run the LLM server and then `python benchmark_v02.py --suite blind`, which will incur provider charges and may produce different results.

## Historical v0.1 run

The 15 guided cases achieved 15/15 matching tool evidence, mean latency about 2.90 seconds, and 7/7 guard checks. The v0.1 evaluator accepted some extra SQL columns. The new v0.2 blind prompts are less prescribed and add five cases, so the two results should not be used as an apples-to-apples estimate of improvement.
