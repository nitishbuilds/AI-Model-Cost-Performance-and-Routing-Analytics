"""Portable aggregate-only import tables with explicit DAX measures."""

import json, base64
import pandas as pd
from pathlib import Path
from .data import OUT

ROOT = Path("powerbi")
MODEL = ROOT / "ModelRouting.SemanticModel" / "definition"
REPORT = ROOT / "ModelRouting.Report" / "definition"
URL = "https://developer.microsoft.com/json-schemas/fabric/"
USD = "$0.00000;($0.00000);$0.00000"
UNIT = "$0.000000"
PCT = "0.00%"
NUM = "0.00"
COUNT = "#,0"


def store(path, schema, **kwargs):
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_text(
        json.dumps(
            {"$schema": URL + schema + "/schema.json", **kwargs},
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )


def frames():
    pairs = pd.read_csv(OUT / "pairs.csv")
    models = pd.read_csv(OUT / "test_models.csv")
    d = pd.read_csv(OUT / "decisions.csv")
    small = pairs[pairs.arm == "20B"].set_index("task_name")
    ref = pairs[pairs.arm == "120B"].set_index("task_name")
    detail = d[
        [
            "task_name",
            "model_name",
            "reason",
            "weight",
            "n",
            "loss_pp",
            "saving_k",
            "upper_pp",
            "downside_k",
            "regressions",
            "recoveries",
        ]
    ].copy()
    for k in [
        "both_correct",
        "both_wrong",
        "regressions",
        "recoveries",
        "accuracy",
        "upper_pp",
        "loss_pp",
        "saving_k",
        "break_even",
    ]:
        detail["small_" + k] = detail.task_name.map(small[k])
    detail["reference"] = detail.task_name.map(ref.accuracy)
    perf = models[models.metric != "f1_score"].drop(
        columns=["metric", "zero_score_usd"]
    )
    return {
        "Strategies": pairs[
            [
                "task_name",
                "arm",
                "weight",
                "n",
                "eligible",
                "cost_k",
                "accuracy",
                "loss_pp",
                "upper_pp",
                "extra_k",
                "saving_k",
                "regressions_rate",
                "recoveries_rate",
                "downside_k",
            ]
        ],
        "Tasks": detail,
        "Pool": perf,
        "Focus": detail[["task_name"]],
        "Tolerance": pd.DataFrame({"points": [0, 1, 2, 5, 10]}),
    }


def measures():
    # Normalize weights only within the explicitly selected set of tasks.
    a = {}
    for label, k, fmt in [
        ("USD per 1k", "cost_k", USD),
        ("Hit rate", "accuracy", PCT),
        ("Loss pp", "loss_pp", NUM),
        ("Extra per 1k", "extra_k", NUM),
        ("Saved per 1k", "saving_k", USD),
        ("Downside", "downside_k", USD),
        ("Gross rate", "regressions_rate", PCT),
        ("Recovered", "recoveries_rate", PCT),
    ]:
        a[label] = (
            f"IF(HASONEVALUE('Strategies'[arm]), DIVIDE(SUMX('Strategies', 'Strategies'[weight] * 'Strategies'[{k}]), SUM('Strategies'[weight])))",
            fmt,
            "Training mix within selected tasks for one strategy.",
        )
    a.update(
        {
            "Requests": (
                "IF(HASONEVALUE('Strategies'[arm]), SUM('Strategies'[n]))",
                COUNT,
                "Matched requests per strategy.",
            ),
            "Coverage": (
                "DIVIDE(SUM('Strategies'[n]), SUM('Strategies'[eligible]))",
                PCT,
                "Matched share of eligible requests.",
            ),
            "Break even": (
                "IF([Saved per 1k] > 0 && [Extra per 1k] > 0, DIVIDE([Saved per 1k], [Extra per 1k]))",
                UNIT,
                "Only cheaper arms with additional errors have this threshold.",
            ),
            "Limit pp": (
                "IF(NOT ISFILTERED('Tolerance'[points]), 2, SELECTEDVALUE('Tolerance'[points]))",
                "0",
                "Default limit is two points. Multiple choices are unsupported.",
            ),
            "Decision": (
                """SWITCH(TRUE(), ISBLANK([Limit pp]) || ISBLANK([Requests]), "Unavailable", MAX('Strategies'[upper_pp]) > [Limit pp], "Above limit", [Saved per 1k] <= 0, "No saving", SELECTEDVALUE('Strategies'[arm]) = "Policy", "Pilot only", "Within limit")""",
                None,
                "Every included task must clear the selected upper loss limit.",
            ),
            "Readout": (
                """VAR cash = CALCULATE([Saved per 1k], 'Strategies'[arm] = "Policy") RETURN SWITCH(TRUE(), ISBLANK(cash) || ISBLANK([Limit pp]), "Unavailable | select one limit", cash <= 0, "Keep 120B | no switch in this mix", "Pilot GSM8K only  |  save " & FORMAT(cash, "$0.00000") & " per 1,000")""",
                None,
                "Report the frozen policy against the selected workload.",
            ),
        }
    )
    t = {}
    for label, k, fmt in [
        ("Pairs", "n", COUNT),
        ("Both right", "small_both_correct", COUNT),
        ("Both wrong", "small_both_wrong", COUNT),
        ("20B only", "small_recoveries", COUNT),
        ("120B only", "small_regressions", COUNT),
        ("Lost", "regressions", COUNT),
        ("Fixed", "recoveries", COUNT),
    ]:
        t[label] = (
            f"SUM('Tasks'[{k}])",
            fmt,
            "Observed paired count, before weighting.",
        )
    for label, k, fmt in [
        ("120B score", "reference", PCT),
        ("20B score", "small_accuracy", PCT),
        ("20B loss pp", "small_loss_pp", NUM),
        ("20B cap pp", "small_upper_pp", NUM),
        ("Mix", "weight", PCT),
        ("Route loss pp", "loss_pp", NUM),
        ("Cap pp", "upper_pp", NUM),
        ("Route saving", "saving_k", USD),
        ("Stress USD", "downside_k", USD),
        ("20B parity", "small_break_even", UNIT),
    ]:
        t[label] = (
            f"IF(HASONEVALUE('Tasks'[task_name]), MAX('Tasks'[{k}]))",
            fmt,
            "Task-specific estimate. Suppress combined contexts.",
        )
    t["Parity note"] = (
        "VAR s = SUMX('Tasks', 'Tasks'[weight] * 'Tasks'[small_saving_k]) VAR e = SUMX('Tasks', 'Tasks'[weight] * 'Tasks'[small_loss_pp] * 10) RETURN SWITCH(TRUE(), ISBLANK([Pairs]), \"Unavailable\", e <= 0 || s <= 0, \"No positive break-even\", FORMAT(DIVIDE(s, e), \"$0.000000\") & \" per extra 20B error\")",
        None,
        "Divide selected weighted savings by extra errors in the same units.",
    )
    t["Turnover"] = (
        'IF(ISBLANK([Pairs]), "Unavailable", FORMAT([120B only], "#,0") & " lost   /   " & FORMAT([20B only], "#,0") & " recovered by 20B")',
        None,
        "Count both directions across selected tasks.",
    )
    t["Pair note"] = (
        'IF(ISBLANK([Pairs]), "Unavailable", FORMAT([Pairs], "#,0") & " paired prompts  |  " & FORMAT([Both right], "#,0") & " correct on both models")',
        None,
        "Display counts for the visible binary tasks.",
    )
    t["Exposure"] = (
        """IF(ISBLANK([Pairs]), "Unavailable", IF(SUM('Tasks'[saving_k]) > 0, "Pilot only  |  " & FORMAT([Lost], "0") & " lost, " & FORMAT([Fixed], "0") & " recovered", "No switch  |  keep 120B"))""",
        None,
        "Summarize turnover for the frozen route.",
    )
    pool = {
        "Chosen task": (
            """IF(NOT ISFILTERED('Focus'[task_name]), "gsm8k", SELECTEDVALUE('Focus'[task_name]))""",
            None,
            "The unfiltered model comparison opens on GSM8K.",
        ),
        "Pool note": (
            'IF(ISBLANK([Chosen task]), "Unavailable | select one task", "Cost and quality  /  " & [Chosen task])',
            None,
            "Never pool distribution summaries across tasks.",
        ),
    }
    for label, k, fmt in [
        ("Quality", "score", PCT),
        ("Input USD", "input_k", USD),
        ("Output USD", "output_k", USD),
        ("Total USD", "cost_k", USD),
        ("USD per correct", "per_correct", UNIT),
        ("Median s", "median_s", "0.000"),
        ("P95 s", "p95_s", "0.000"),
        ("Rank", "quality_rank", "0"),
        ("Sample", "n", COUNT),
    ]:
        pool[label] = (
            f"""VAR focusTask = [Chosen task] RETURN IF(HASONEVALUE('Pool'[model_name]) && NOT ISBLANK(focusTask), CALCULATE(MAX('Pool'[{k}]), 'Pool'[task_name] = focusTask))""",
            fmt,
            "Read a single task and model cell. Undefined ratios remain blank.",
        )
    return {"Strategies": a, "Tasks": t, "Pool": pool, "Focus": {}, "Tolerance": {}}


def generate():
    store(
        ROOT / "ModelRouting.pbip",
        "pbip/pbipProperties/1.0.0",
        version="1.0",
        artifacts=[{"report": {"path": "ModelRouting.Report"}}],
        settings={"enableAutoRecovery": True},
    )
    store(
        MODEL.parent / "definition.pbism",
        "item/semanticModel/definitionProperties/1.0.0",
        version="4.0",
        settings={},
    )
    store(
        REPORT.parent / "definition.pbir",
        "item/report/definitionProperties/2.0.0",
        version="4.0",
        datasetReference={"byPath": {"path": "../ModelRouting.SemanticModel"}},
    )
    (MODEL / "tables").mkdir(exist_ok=True, parents=True)
    (MODEL / "database.tmdl").write_text("database\n\tcompatibilityLevel: 1600\n")
    data = frames()
    (MODEL / "model.tmdl").write_text(
        "model Model\n\tculture: en-US\n\tdefaultPowerBIDataSourceVersion: powerBI_V3\n\tsourceQueryCulture: en-US\n\n"
        + "".join(f"ref table '{n}'\n" for n in data)
    )
    for name, df in data.items():
        lines = [f"table '{name}'"]
        for label, (expr, fmt, description) in measures()[name].items():
            lines += ["", "\t/// " + description, f"\tmeasure '{label}' = {expr}"]
            if fmt:
                lines += ["\t\tformatString: " + fmt]
        types = []
        for col, dtype in df.dtypes.items():
            typ, m = {
                "i": ("int64", "Int64.Type"),
                "O": ("string", "text"),
                "f": ("double", "nullable number"),
            }[dtype.kind]
            types.append(f'"{col}" = {m}'.replace('"', ""))
            lines += [
                "",
                f"\tcolumn '{col}'",
                "\t\tdataType: " + typ,
                "\t\tsummarizeBy: none",
                "\t\tsourceColumn: " + col,
            ]
        blob = base64.b64encode(
            df.to_json(orient="values", double_precision=15).encode()
        ).decode()
        chunks = " & ".join(
            '"' + blob[i : i + 20000] + '"' for i in range(0, len(blob), 20000)
        )
        lines += [
            "",
            f"\tpartition '{name}' = m",
            "\t\tmode: import",
            "\t\tsource =",
            "\t\t\tlet",
            "\t\t\t    // Decode the pinned aggregate snapshot into typed rows.",
            "\t\t\t    Rows = Json.Document(Binary.FromText("
            + chunks
            + ", BinaryEncoding.Base64)),",
            "\t\t\t    Data = #table(type table [" + ", ".join(types) + "], Rows)",
            "\t\t\tin",
            "\t\t\t    Data",
        ]
        (MODEL / "tables" / (name + ".tmdl")).write_text(
            "\n".join(lines) + "\n", encoding="utf-8"
        )
