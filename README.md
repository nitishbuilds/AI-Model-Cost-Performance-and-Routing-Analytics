# AI Model Cost, Quality & Routing Analysis

Can a cheaper model reduce inference costs without exceeding a two-point accuracy loss limit on any task?

**Pilot Gemma 2 9B on GSM8K only.** Keep GPT-OSS 120B on the other 11 binary tasks. At the training task mix, this saves an estimated **$0.01624 per 1,000 requests (34.85%)** and raises accuracy by **0.77 percentage points**. The policy still loses 50 answers that 120B got right.

| Strategy | USD / 1,000 | Accuracy | Change (pp) | Lost / recovered |
|---|---:|---:|---:|---:|
| GPT-OSS 120B | $0.04661 | 76.57% | 0.00 | 0 / 0 |
| **Frozen routing** | **$0.03037** | **77.34%** | **+0.77** | **50 / 85** |
| GPT-OSS 20B | $0.01330 | 70.98% | −5.59 | 304 / 128 |
| Cogito v2.1 671B | $0.43712 | 79.55% | +2.98 | 167 / 397 |

All four strategies cover **3,679 of 3,679 unseen binary prompts**. Costs and accuracy use fixed training shares. Lost and recovered answers are actual paired counts versus 120B on the observed test mix. Cogito had the highest development accuracy. The [full comparison](results/overall.csv) includes uncertainty and response times.

## Key findings

### Where the switch works

On 500 GSM8K arithmetic problems, Gemma scored **74.4%** against **67.4%** for 120B and cost $0.02445 versus $0.17194 per 1,000. It retained 287 correct answers, recovered 85 and lost 50. Both missed 78. The upper 95% bound on accuracy loss was −0.84 points, inside the illustrative 2-point limit. Median response time rose from 4.00 to 5.13 seconds, while P95 fell from 10.79 to 8.85 seconds.

This result depends on knowing the queue tag before serving a request. GSM8K represents 11.01% of the training mix and 13.59% of the test mix. At those shares the policy saves $0.01624 and $0.02004 per 1,000 respectively. Without this queue there is no change. Seven other proposed switches had inconclusive validation results. Four tasks had no cheaper development qualifier. See the [task decisions](results/decisions.csv) and [selection record](policy/v1.json).

**Check failure severity before rollout.** At the fixed mix the policy recovers 18.72 answers and loses 11.01 per 1,000. Charging one cent for each lost answer and crediting nothing for recoveries turns the saving into a **$0.09389 loss per 1,000**. A pilot should measure actual charges, blinded grades, error severity and end-to-end timing on representative requests.

### Why a blanket switch is risky

- Fixed 20B saves $0.03332 per 1,000 but adds 55.92 net errors. An additional error costing just **$0.000596** erases the savings. At one cent per net error, the estimated loss is $0.52592 per 1,000.
- A lower token rate can still cost more per request. On MATH, Gemma costs $0.10 per million output tokens against $0.60 for 120B, yet costs $0.02590 versus $0.02145 per 1,000. The reference recorded 164 empty outputs there. Failed attempts retain their known costs.
- On GSM8K, excluding every prompt with any empty candidate response reduces Gemma’s lead to 4.53 points on 464 prompts. Both GPT-OSS models scored zero on AIME and HumanEval. A tie at zero gives little assurance. [Exclusion sensitivity](results/sensitivity_tasks.csv) and [paired outcomes](results/pairs.csv) show where results are fragile.

## Reports and supporting evidence

- [Two-page decision memo](reports/decision.pdf) · [Excel scenario workbook](reports/scenario.xlsx) · [Power BI project files](powerbi)
- [All 18 models by task](results/test_models.csv) · [Coverage](results/coverage.csv) · [Full evaluation spend](results/spend.csv)
- [Methods and data dictionary](docs/methods.md) · [Validation record](docs/validation.md) · [Python](analysis) · [DuckDB SQL](sql)

## Methodology and reproducibility

The source is [ulab-ai/xRouteBench](https://huggingface.co/datasets/ulab-ai/xRouteBench/tree/ea4b6e1b29d9a734f55f0a637baf326bad6aa681), revision `ea4b6e1b29d9a734f55f0a637baf326bad6aa681`. Estimates use each recorded run’s own token counts and the benchmark [rate card](results/prices.csv). Latency reflects those runs. These figures cannot establish production billing or reliability. The separate 50-prompt SQuAD sample uses mean F1 and has no routing recommendation. See [Feng et al., LLMRouter](https://arxiv.org/abs/2608.06867).

### Reproduce the analysis

Use Python 3.12 from the repository root in an activated virtual environment.

```sh
python -m pip install -r requirements.txt
python -m analysis.build
python -m unittest discover -v
```

The build downloads three pinned Parquets on first use, verifies the [manifest](results/source.json), computes the tables, reconciles the editable workbook and regenerates the PDF and Power BI project. A validated cache supports offline builds. Tests work offline from the published aggregates. The [separate refit procedure](docs/methods.md) uses training outcomes only.

For Power BI Desktop, download and extract the complete repository, open [ModelRouting.pbip](powerbi/ModelRouting.pbip) with both sibling folders intact and choose Refresh. Power Query imports embedded aggregates. The [workbook](reports/scenario.xlsx) uses blue inputs for hypothetical traffic, weights, error penalty and loss tolerance. Neither report can reselect a model.
