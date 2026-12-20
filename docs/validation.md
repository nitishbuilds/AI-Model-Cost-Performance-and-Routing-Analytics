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

This validation covers file structure, query syntax and aggregate arithmetic. Power BI Desktop refresh, DAX execution, visual layout and interaction were not exercised in the native application. Workbook runtime checks used LibreOffice on Linux. The benchmark supplies the grades and timings. No independent grading or production experiment was performed.

## Repeat checks

- `python -m unittest discover -v` runs offline from the published files, including temporary fixtures for duplicate keys, missing telemetry and protected image handling.
- `python -m analysis.schemas` resolves Microsoft schemas on the first run and caches them locally.
- `python tests/recalculate.py` requires LibreOffice with `soffice` on the path. It leaves published inputs unchanged.
