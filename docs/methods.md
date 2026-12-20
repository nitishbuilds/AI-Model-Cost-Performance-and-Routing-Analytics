# Methods and data dictionary

## Population and provenance

[Feng et al. (2026), LLMRouter](https://arxiv.org/abs/2608.06867) describe the routing benchmark. The [dataset card](https://huggingface.co/datasets/ulab-ai/xRouteBench) and pinned tree give no general redistribution license. Consult the source terms for each underlying task before reuse. This analysis distributes aggregate statistics and a reproducible reader. No underlying content is relicensed.

[Preflight](../analysis/source.py) resolves revision ea4b6e1b29d9a734f55f0a637baf326bad6aa681 through the dataset API and checks SHA-256 digests, footers, schemas and counts. The [manifest](../results/source.json) records the initial receipt. Each local build writes its own receipt in the private cache. The only inputs are the two llmrouter_generic splits and llm_candidates/train. No model calls or execution of responses are involved.

| Population | Training | Holdout |
|---|---:|---:|
| Recorded evaluations | 80,802 | 67,122 |
| Task and embedding instances, all with 18 candidates | 4,489 | 3,729 |
| Distinct query and ordered choice groups | 4,487 | 3,729 |
| Excluded duplicate instances | 1 | 0 |
| Excluded instances with conflicting context | 2 | 0 |
| Excluded train-overlapping test groups | — | 0 |
| Retained SQuAD groups | 400 | 50 |
| Retained binary groups | 4,086 | 3,679 |

The published training count of 4,487 matches distinct content. The 4,489 instances include a second ARC Challenge instance with the same options and reference, and a prompt shared by MATH and AIME with different references. The audit keeps the lowest embedding ID for the ARC repeat and isolates both conflicting instances. The overlap rule uses **all** training content before exclusions. Including overlaps changes nothing on this revision.

The internal key is split, task name and embedding ID, then model name. Query, choices, grading method, raw task ID and reference must agree within each instance. The cross-split fingerprint is SHA-256 of UTF-8 JSON containing the exact query and choices, including nulls. It preserves whitespace, case, notation and option order. It excludes the answer, metric, task, model, evaluation and split. Grading context and references are checked separately. Exact matching cannot detect paraphrases. Raw IDs remain local. Missing task IDs affect 3,050 training and 2,600 test instances. Non-null IDs recur within AIME on 74 and 2 instances respectively. [Coverage](../results/coverage.csv) counts affected instances, including those removed. Exact duplicate rows and repeated execution keys were both zero.

## Eligibility and selection

1. The comparison requires all 18 models on the same content, a unique price per model, finite nonnegative counts and prices, consistent token totals, positive recorded times and valid scores. Incomplete panels are excluded as groups. Invalid telemetry or contradictory execution keys stop this version for review. No panel was lost to telemetry. Binary metrics are em_mc, GSM8K, MATH and code_eval on the exact [task map](../policy/v1.json). SQuAD f1_score is continuous. The supplied grades are accepted as recorded.
2. Each retained binary training prompt has one vote in its task’s reference weight. Within task, sort groups by SHA-256 of the seed 20260815, a vertical bar and the prompt fingerprint. The first rounded 70% form development. The remainder form internal validation. At least 30 pairs are required per stage to nominate and confirm a switch. This floor excludes very small samples and does not guarantee statistical power.
3. Rank development models by weighted accuracy, then lower mean cost and lexical model ID to choose one quality baseline. For each task, screen all candidates for positive savings and loss no greater than 2 percentage points. Nominate the least costly, then favor higher accuracy and lexical ID. Freeze all eight nominations together before validation. No runner-up can replace a failed nominee. See [development scores](../policy/screen.csv).
4. Require positive validation savings and a simultaneous upper loss limit of 2 points, an illustrative risk budget. For n independent prompt groups let r be regressions and h recoveries. Subtract the lower Clopper–Pearson bound for h/n from the upper bound for r/n. Each tail gets 0.05 divided by twice the number of proposals. This union bound protects the family even though disagreement directions are dependent. It remains conservative with no discordances. Only GSM8K passed, with 5 regressions and 27 recoveries among 135 validation pairs. Keep 120B otherwise.
5. The [policy](../policy/v1.json), [digest](../policy/v1.sha256) and screen were frozen before reading test outcomes. Only identity fields and file checks were used on test beforehand. A normal build verifies the pinned inputs and loads the policy. Run `python -m analysis.selection` separately to reproduce the train-only fit. It rewrites the policy artifacts, so compare the digest before building. The rule sees a pre-existing task label only. No post-request signals enter routing.

## Reading the results

| File or field | Interpretation |
|---|---|
| [Prices](../results/prices.csv) | model_name joins many runs to one service and api_model_id. Rates are USD per million input or output tokens. |
| [Spend](../results/spend.csv) | All executions including excluded instances. Input and output totals sum to $13.52156 for train and $12.05085 for test. These totals evaluate all candidates, while each strategy buys one run per prompt. |
| [Training models](../results/train_models.csv) and [test models](../results/test_models.csv) | One row per model and retained task. Score is mean F1 on SQuAD and fraction correct elsewhere. Rank 1 is highest within task. Ties share rank. |
| [Pairs](../results/pairs.csv) | Each task and strategy uses the same n. Weight is training share. Observed share uses holdout n. Coverage is n divided by eligible distinct binary groups. Outcome counts and rates refer to actual pairs. |
| [Decisions](../results/decisions.csv) | One row per binary task. Model is the frozen assignment. Reason records fallback or the holdout decision. Unchanged routes have exactly zero loss by identity. |
| [Overall](../results/overall.csv) | Rates, costs and differences use training weights. Counts are observed. Switched is the weighted share away from 120B. Loss and saving intervals are paired bootstrap percentiles. |
| [Sensitivity](../results/sensitivity.csv) | Observed mix uses actual holdout shares. Other cases drop whole groups if any execution is empty or long. Missing AIME support suppresses fixed-mix estimates. [Task details](../results/sensitivity_tasks.csv) show retained cells only. |
| [Telemetry](../results/telemetry.csv) | Zero-output counts and outputs at least 512 tokens by task and model. This diagnostic threshold does not establish truncation. No finish reason is supplied. |
| [Training checks](../results/train_checks.csv) and [test checks](../results/test_checks.csv) | Source nulls by column, exact duplicates and invalid telemetry, in evaluation rows. Missing choices can be legitimate for open answers. |

**Unit economics.** Row USD equals (input tokens × input rate + output tokens × output rate) / 1,000,000. Fields ending in `_k` use 1,000 requests. Input and output costs use the selected model’s own lengths. Per-correct cost divides total cohort USD by binary successes, leaving zero successes undefined. Failure USD covers incorrect binary attempts. No-credit spend includes zero F1 on the full benchmark. Empty responses coincide with 948 training and 1,120 test zero-output runs, all without credit. Their input costs remain. The cause of empty outputs is unknown.

**Risk.** Loss in percentage points equals 100 × (regressions − recoveries) / n. A positive loss means more errors. Task upper bounds on holdout use the same paired construction with one comparison per interval, without simultaneous claims across exploratory baselines. The single confirmed switch must still save money, have at least 30 test pairs and clear the limit to support a pilot. Overall 95% intervals resample paired prompt groups 4,000 times within tasks at fixed weights and seed 20260815. They condition on the frozen rule and benchmark mix. Repeated templates may reduce effective independence. Overall median and P95 invert the request-level weighted empirical distribution. Task quantiles use continuous interpolation.

**Scenarios.** Savings are reference minus alternative. Break-even USD per extra error is savings divided by net extra errors only when both are positive. Cheaper ties or improvements dominate on these two dimensions. Higher spend with better quality requires a separate willingness-to-pay decision. Zero savings and no improvement offer no financial advantage. Missing support yields no conclusion. At a common penalty, subtract net extra errors times that penalty from savings. For unequal penalties, price each task’s errors before applying its share and summing. The downside charges regressions alone. Scenario traffic is a positive whole number up to 10¹⁵ and penalty ranges from zero to 10¹⁵ USD. Weights and the tolerance lie between 0% and 100%. The allowed deviation from a full mix is 0.0001 percentage points. The workbook checks the worst active task bound without changing assignments.
