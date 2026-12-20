# Validation record

The release targets the pinned source revision and [policy v1](../policy/v1.json). The methods and denominators appear in the [data dictionary](methods.md).

| Area | Evidence and scope |
|---|---|
| Source | Resolved the full revision. Verified three file digests, schemas and footers. Checked content groups, reference consistency, candidate sets, repeated identifiers and split overlap. |
| Accounting | DuckDB row costs reconcile to independent Python token-rate products for input and output. Each of the four strategies covers 3,679 binary holdout prompts. All task disagreement counts reconcile to paired accuracy changes. |
| Selection | Nominees and single-model baseline use development only. Validation uses one nominee per task and simultaneous bounds. Tests reject non-training input and isolate holdout label changes. A fresh-cache rebuild reproduced the tables, policy and PDF byte for byte. An isolated report build reproduced the Power BI files from the published aggregates. The workbook remained unchanged. |
| Decision memo | Inspected both pages rendered with PDFium, including the net-benefit curve and task table. Tests compare the headline costs and accuracy to aggregate outputs. |
| Scenario workbook | Reconciled source cells, matched volumes, default spend, error counts, downside and parity to the comparison tables. Reviewed rendered sheets. LibreOffice Calc recalculated disposable copies with formula caches removed. Doubling traffic doubled policy spend from $3.03697 to $6.07394. A higher loss tolerance changed the 20B risk flag. Blank penalty, negative penalty, invalid mix, out-of-range tolerance and nonpositive or fractional traffic suppressed conclusions. |
| Power BI | The PBIP, PBIR and semantic descriptor files passed Microsoft JSON schema checks. Microsoft Analysis Services 19.120.4 deserialized the TMDL model. Power Query Parser 6.1.0 parsed the eight import expressions. Tests inspect field bindings, visual bounds, table width budgets, scenario arithmetic and decoded snapshot values. |
| Reading formats | Reviewed the local Markdown rendering at 1,120 and 390 pixels. The comparison table scrolls within its own width on narrow screens. Verified relative document links and report regeneration. |

The [expected contexts](../tests/expected.json) describe independent arithmetic checks against the embedded aggregates. In page order the values are policy volume, cost, loss, extra errors and coverage, then both correct, 20B only, 120B only and both wrong, then Gemma accuracy, cost, median and P95, then routing regressions, recoveries and 20B parity. The pool defaults to GSM8K. Multiple pool tasks have no valid latency comparison. Empty cells and zero-success costs remain undefined.

## Windows Power BI Desktop

The project owner opened and rendered all four redesigned pages in Power BI Desktop on Windows. The visible values in the four populated captures agree with the published aggregates at the displayed precision.

| Page and selection | Values checked |
|---|---|
| Executive Decision · All tasks, 2 pp tolerance | The [frozen policy](../results/overall.csv) reroutes 11.01% of the training mix, saves 34.85% ($0.01624 per 1,000 requests) and achieves 77.34% accuracy, up 0.77 pp from GPT-OSS 120B. |
| Task Performance · All binary tasks | Of [3,679 matched prompts](../results/pairs.csv), both models answered 2,461 correctly and 786 incorrectly. Fixed 20B lost 304 answers and recovered 128. Separate SQuAD mean F1 scores were 0.2464 for 20B and 0.2195 for 120B. |
| Cost and Latency · GSM8K | Accuracy, cost per 1,000 and cost per correct answer agree across the [18 ranked models](../results/test_models.csv). Gemma 2 9B scored 74.40% at $0.02445 per 1,000 requests. |
| Routing Economics · All tasks, $0.01 per error | The [policy](../results/overall.csv) lost 50 answers and recovered 85. Charging for regressions alone gives a loss of $0.09389 per 1,000 requests. Fixed 20B breaks even at $0.000596 per additional error. |

The captures establish rendering and visible results for these selections. They do not establish refresh reliability, behavior under other filter combinations or comprehensive DAX execution. Workbook runtime checks used LibreOffice on Linux. The benchmark supplies the grades and timings. No independent grading or production experiment was performed.

## Repeat checks

- `python -m unittest discover -v` runs offline from the published files, including temporary fixtures for duplicate keys, missing telemetry and protected image handling.
- `python -m analysis.schemas` resolves Microsoft schemas on the first run and caches them locally.
- `python tests/recalculate.py` requires LibreOffice with `soffice` on the path. It leaves published inputs unchanged.
