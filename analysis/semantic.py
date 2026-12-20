"""Portable aggregate-only import tables with explicit DAX measures."""

import json, base64
import pandas as pd
from pathlib import Path
from .data import OUT, REF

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


CHANGE = '+0.00" pp";-0.00" pp";0.00" pp"'
SECONDS = '0.00" s"'
ARMS = {
    "120B": "GPT-OSS 120B",
    "20B": "GPT-OSS 20B",
    "Policy": "Frozen policy",
    "Quality": "Cogito v2.1 671B",
}
TASKS = dict(
    zip(
        "aime_2020_2024 arc_challenge boolq commonsense_qa gsm8k hellaswag human_eval math mbpp mmlu mmlu_pro openbook_qa".split(),
        "AIME 2020–24|ARC Challenge|BoolQ|CommonsenseQA|GSM8K|HellaSwag|HumanEval|MATH|MBPP|MMLU|MMLU Pro|OpenBookQA".split(
            "|"
        ),
        strict=True,
    )
)
MODELS = {
    "gemma-2-9b-it": "Gemma 2 9B",
    "gpt-oss-120b": ARMS["120B"],
    "gpt-oss-20b": ARMS["20B"],
    "cogito-v2-1-671b": ARMS["Quality"],
    "rnj-1-instruct": "Rnj 1",
    "deepseek-v3.1": "DeepSeek V3.1",
    "llama-3-8b-instruct-lite": "Llama 3 8B Lite",
    "llama3-70b-instruct": "Llama 3 70B",
    "llama-3.3-70b-instruct-turbo": "Llama 3.3 70B Turbo",
    "llama-4-maverick": "Llama 4 Maverick",
    "qwen2.5-7b-instruct": "Qwen 2.5 7B",
    "qwen2.5-7b-instruct-turbo": "Qwen 2.5 7B Turbo",
    "qwen3-next-80b-a3b-instruct": "Qwen3 Next 80B",
    "qwen3-coder-next": "Qwen3 Coder Next",
    "mixtral-8x7b-instruct-v0.1": "Mixtral 8×7B",
    "mixtral-8x22b-instruct-v0.1": "Mixtral 8×22B",
    "mistral-7b-instruct-v0.3": "Mistral 7B",
    "mistral-small-3-24b-instruct": "Mistral Small 24B",
}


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
    for df in (detail, pairs):
        df["task"] = df.task_name.map(TASKS.__getitem__)
    detail["assignment"] = detail.model_name.map(MODELS.__getitem__)
    pairs["strategy"] = pairs.arm.map(ARMS.__getitem__)
    pairs["rerouted"] = (pairs.model_name != REF).astype(int)
    perf["candidate"] = perf.model_name.map(MODELS.__getitem__)
    perf["role"] = "Other models"
    perf.loc[perf.model_name == REF, "role"] = "Reference"
    chosen = perf.task_name.map(detail.set_index("task_name").model_name)
    perf.loc[perf.model_name == chosen, "role"] = "Frozen assignment"
    perf.loc[(perf.model_name == chosen) & (chosen == REF), "role"] = (
        "Reference + assignment"
    )
    # Ties at the fourth cheapest price remain visible. Never rank to select a route.
    perf["compare"] = (
        (perf.groupby("task_name").cost_k.rank(method="min") <= 4)
        | (perf.role != "Other models")
    ).astype(int)
    data = {
        "Strategies": pairs[
            [
                "task_name",
                "arm",
                "task",
                "strategy",
                "rerouted",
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
        "Focus": detail[["task_name", "task"]].copy(),
        "Curve": pd.DataFrame({"penalty": [i / 100000 for i in range(121)]}),
        "Scenario": pd.DataFrame(
            {
                "price": [
                    0.0,
                    0.0001,
                    0.00025,
                    0.0005,
                    0.000596,
                    0.00075,
                    0.001,
                    0.002,
                    0.005,
                    0.01,
                    0.02,
                    0.05,
                    0.1,
                    1.0,
                ]
            }
        ),
        "Impact": pd.DataFrame(
            {
                "component": [
                    "Inference saving",
                    "Error effect",
                    "Net benefit",
                    "No recovery credit",
                ],
                "sequence": [1, 2, 3, 4],
            }
        ),
        "Tolerance": pd.DataFrame({"points": [0, 1, 2, 5, 10]}),
    }

    # Native strict single selection can fall back to the first available item.
    # Sort the effective default first as well as storing the filter explicitly.
    for name, col, default in [
        ("Focus", "task", "GSM8K"),
        ("Scenario", "price", 0.01),
        ("Tolerance", "points", 2),
    ]:
        values = data[name][col]
        data[name]["display_order"] = (
            values.rank().where(values != default, 0).astype(int)
        )
    return data


def strategy_measures(a):
    a["Accuracy change"] = (
        "IF(NOT ISBLANK([Loss pp]), -[Loss pp])",
        CHANGE,
        "Gain in points compared with GPT-OSS 120B.",
    )
    a["Worst bound"] = (
        "IF(HASONEVALUE('Strategies'[arm]) && COUNT('Strategies'[upper_pp]) = COUNTROWS('Strategies'), MAX('Strategies'[upper_pp]))",
        CHANGE,
        "Highest task-level 95% upper loss bound, in points.",
    )
    a["Guardrail"] = (
        """VAR bound = [Worst bound] RETURN IF(NOT ISBLANK(bound), CONCATENATEX(FILTER('Strategies','Strategies'[upper_pp] = bound), 'Strategies'[task], ", ", 'Strategies'[task], ASC))""",
        None,
        "Tasks at the maximum upper loss bound, including ties.",
    )
    a["Decision"] = (
        """SWITCH(TRUE(), ISBLANK([Requests]) || ISBLANK([Saved per 1k]) || ISBLANK([Worst bound]), "Unavailable", SELECTEDVALUE('Strategies'[arm]) = "120B", "Reference", ISBLANK([Limit pp]), "Choose one limit", [Worst bound] > [Limit pp], IF([Accuracy change] > 0, "Overall gain, task above limit", "Task above limit"), [Saved per 1k] < 0, "Higher spend", [Saved per 1k] = 0, "No saving", SELECTEDVALUE('Strategies'[arm]) = "Policy", "Controlled pilot", "Within limit")""",
        None,
        "Compare the highest individual task bound with the scenario limit. This does not refit the policy.",
    )
    a["Switched share"] = (
        "IF(HASONEVALUE('Strategies'[arm]), DIVIDE(SUMX('Strategies', 'Strategies'[weight] * 'Strategies'[rerouted]), SUM('Strategies'[weight])))",
        PCT,
        "Training weight assigned away from the reference.",
    )
    for label, metric in [
        ("Reference spend", "USD per 1k"),
        ("Policy spend", "USD per 1k"),
        ("Policy accuracy", "Hit rate"),
        ("Policy gain", "Accuracy change"),
        ("Rerouted share", "Switched share"),
        ("Policy verdict", "Decision"),
    ]:
        arm = "120B" if label == "Reference spend" else "Policy"
        a[label] = (
            f"""CALCULATE([{metric}], REMOVEFILTERS('Strategies'[strategy]), 'Strategies'[arm] = "{arm}")""",
            a[metric][1],
            "Hold strategy fixed and retain the selected training mix.",
        )
    a["Spend reduction"] = (
        "VAR baseCost = [Reference spend] VAR routeCost = [Policy spend] RETURN IF(baseCost > 0 && NOT ISBLANK(routeCost), DIVIDE(baseCost - routeCost, baseCost))",
        PCT,
        "Relative change from weighted costs, never the mean of task percentages.",
    )
    a["Readout"] = (
        """VAR verdict = [Policy verdict] VAR cash = [Reference spend] - [Policy spend] RETURN SWITCH(TRUE(), ISBLANK([Reference spend]) || ISBLANK([Policy spend]), "No matching workload", ISBLANK([Limit pp]), "Select one loss limit", verdict = "Controlled pilot", "Pilot Gemma on GSM8K only   ·   Estimated saving " & FORMAT(cash, "$0.00000") & " per 1,000", verdict = "No saving", "Keep GPT-OSS 120B   ·   No saving for this mix", "Keep GPT-OSS 120B   ·   " & verdict)""",
        None,
        "Use the decision table guardrail and the fixed policy costs.",
    )


def task_measures(t):
    t["20B change"] = (
        "IF(NOT ISBLANK([20B loss pp]), -[20B loss pp])",
        CHANGE,
        "20B accuracy less 120B accuracy.",
    )
    for label, op in [("Gain", ">="), ("Decline", "<")]:
        t[label] = (
            f"VAR delta = [20B change] RETURN IF(NOT ISBLANK(delta) && delta {op} 0, delta)",
            CHANGE,
            "Separate positive and negative changes on the same axis.",
        )
    t["Policy change"] = (
        "IF(NOT ISBLANK([Route loss pp]), -[Route loss pp])",
        CHANGE,
        "Task accuracy relative to 120B.",
    )
    # Keep unchanged assignments numeric and visually quiet in the matrix.
    for k in ("Policy change", "Route saving"):
        expr, fmt, doc = t[k]
        t[k] = (expr, fmt.rsplit(";", 1)[0] + ';"—"', doc)
    t["Exceptions title"] = (
        """IF(MAX('Tasks'[small_loss_pp]) > 0, "Declines only   /   Upper bound measures possible loss vs 120B", "No declines in selected tasks")""",
        None,
        "Explain an empty exceptions table when the models tie.",
    )
    t["Pair note"] = (
        """IF(ISBLANK([Pairs]), "No matching pairs", "Fixed 20B vs 120B   ·   " & FORMAT([120B only] - [20B only], "#,0;−#,0;0") & " net additional errors   ·   " & FORMAT([Both wrong], "#,0") & " both wrong")""",
        None,
        "Observed outcomes without training weights.",
    )
    for prefix, stem in (("Policy", ""), ("20B", "small_")):
        for metric, col, mult, fmt in [
            ("saving", "saving_k", 1, USD),
            ("extra", "loss_pp", 10, NUM),
            ("gross", "regressions", 1000, NUM),
        ]:
            x = f"'Tasks'[{stem}{col}]"
            if metric == "gross":
                x = f"DIVIDE({x}, 'Tasks'[n])"
            t[prefix + " " + metric] = (
                f"IF(MIN('Tasks'[n]) > 0 && COUNT('Tasks'[{stem}{col}]) = COUNTROWS('Tasks'), DIVIDE(SUMX('Tasks', 'Tasks'[weight] * {mult} * {x}), SUM('Tasks'[weight])))",
                fmt,
                "Per 1,000 requests at selected, normalized training weights.",
            )
        t[prefix + " curve"] = (
            f"VAR pricePoint = SELECTEDVALUE('Curve'[penalty]) RETURN IF(NOT ISBLANK(pricePoint) && NOT ISBLANK([{prefix} saving]) && NOT ISBLANK([{prefix} extra]), [{prefix} saving] - pricePoint * [{prefix} extra])",
            USD,
            "Net benefit on an independent grid of hypothetical penalties.",
        )
        t[prefix + " impact"] = (
            f"""VAR cash = [{prefix} saving] VAR penaltyUSD = [Error price] VAR effectUSD = -penaltyUSD * [{prefix} extra] RETURN IF(NOT ISBLANK(cash) && NOT ISBLANK(penaltyUSD) && NOT ISBLANK([{prefix} extra]) && NOT ISBLANK([{prefix} gross]), SWITCH(SELECTEDVALUE('Impact'[sequence]), 1, cash, 2, effectUSD, 3, cash + effectUSD, 4, cash - penaltyUSD * [{prefix} gross]))""",
            USD,
            "The fourth bar charges regressions and gives no recovery credit.",
        )
    t["Fixed threshold"] = (
        "IF([20B saving] > 0 && [20B extra] > 0, DIVIDE([20B saving], [20B extra]))",
        UNIT,
        "Fixed 20B only. Blank when there is no positive crossing.",
    )
    t["Error price"] = (
        "IF(ISFILTERED('Scenario'[price]), SELECTEDVALUE('Scenario'[price]), 0.01)",
        UNIT,
        "Hypothetical USD per error. Clearing restores one cent.",
    )
    t["Zero benefit"] = (
        "IF(NOT ISBLANK([20B curve]), 0)",
        USD,
        "Zero net benefit relative to GPT-OSS 120B.",
    )
    t["Exposure"] = (
        """VAR cash = [Policy saving] RETURN SWITCH(TRUE(), ISBLANK(cash) || ISBLANK([Policy gross]), "No matching workload", ISBLANK([Error price]), "Select one error price", cash < 0, "Policy costs more than 120B", cash = 0, "No inference saving vs 120B", "GSM8K pilot only   ·   Without recovery credit " & FORMAT(cash - [Error price] * [Policy gross], "$0.00000;−$0.00000;$0.00000") & " per 1,000")""",
        None,
        "Charge weighted policy regressions at the selected penalty.",
    )
    t["Impact title"] = (
        """IF(ISBLANK([Error price]), "Choose one penalty", "Impact per 1,000 at " & FORMAT([Error price], "$0.000000") & " per error")""",
        None,
        "State the point comparison independently of the curve.",
    )
    t["Parity title"] = (
        """SWITCH(TRUE(), ISBLANK([20B saving]) || ISBLANK([20B extra]), "Fixed 20B · Unavailable", ISBLANK([Fixed threshold]), "Fixed 20B · No positive crossing", "Fixed 20B · Break-even per error")""",
        None,
        "Distinguish missing parity from zero.",
    )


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
            f"IF(HASONEVALUE('Strategies'[arm]) && COUNT('Strategies'[{k}]) = COUNTROWS('Strategies'), DIVIDE(SUMX('Strategies', 'Strategies'[weight] * 'Strategies'[{k}]), SUM('Strategies'[weight])))",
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
        }
    )
    strategy_measures(a)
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
    task_measures(t)
    f = (
        pd.read_csv(OUT / "test_models.csv")
        .query("task_name == 'squad'")
        .set_index("model_name")
    )
    txt = f"20B   {f.loc['gpt-oss-20b','score']:.4f}     /     120B   {f.loc[REF,'score']:.4f}     ·     {int(f.loc[REF,'n'])} prompts"
    t["SQuAD result"] = (
        f'"{txt}"',
        None,
        "Separate F1 snapshot outside binary task filters.",
    )
    pool = {
        "Chosen task": (
            """IF(NOT ISFILTERED('Focus'), "gsm8k", SELECTEDVALUE('Focus'[task_name]))""",
            None,
            "The unfiltered model comparison opens on GSM8K.",
        ),
    }
    for label, k, fmt in [
        ("Quality", "score", PCT),
        ("Input USD", "input_k", USD),
        ("Output USD", "output_k", USD),
        ("Total USD", "cost_k", USD),
        ("USD per correct", "per_correct", UNIT),
        ("Median s", "median_s", SECONDS),
        ("P95 s", "p95_s", SECONDS),
        ("Rank", "quality_rank", "0"),
        ("Sample", "n", COUNT),
    ]:
        pool[label] = (
            f"""VAR focusTask = [Chosen task] RETURN IF(HASONEVALUE('Pool'[model_name]) && NOT ISBLANK(focusTask), CALCULATE(SELECTEDVALUE('Pool'[{k}]), KEEPFILTERS('Pool'[task_name] = focusTask)))""",
            fmt,
            "Read a single task and model cell. Undefined ratios remain blank.",
        )
    pool["Pool note"] = (
        """VAR k = [Chosen task] VAR labelTask = LOOKUPVALUE('Focus'[task], 'Focus'[task_name], k) VAR picked = LOOKUPVALUE('Tasks'[assignment], 'Tasks'[task_name], k) RETURN IF(ISBLANK(picked), "Select one supported task", labelTask & "   /   Frozen assignment   " & picked & "     ·     Reference   GPT-OSS 120B")""",
        None,
        "Identify the frozen route independently of model clicks.",
    )
    for metric in ("Input USD", "Output USD", "Median s", "P95 s"):
        pool["Compare " + metric] = (
            f"CALCULATE([{metric}], KEEPFILTERS('Pool'[compare] = 1))",
            pool[metric][1],
            "Four cheapest for this task including ties, plus reference and assignment.",
        )
    return {
        "Strategies": a,
        "Tasks": t,
        "Pool": pool,
        "Focus": {},
        "Tolerance": {},
        "Scenario": {},
        "Curve": {},
        "Impact": {},
    }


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
            if col in ("price", "penalty"):
                lines.append("\t\tformatString: " + UNIT)
            if (name, col) in {
                ("Focus", "task"),
                ("Tolerance", "points"),
                ("Scenario", "price"),
            }:
                lines.append("\t\tsortByColumn: display_order")
            if col == "component":
                lines.append("\t\tsortByColumn: sequence")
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
