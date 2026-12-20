"""Generate native PBIR pages and the linked aggregate import model."""

import json, hashlib
from .semantic import generate, REPORT, store, measures, ARMS
from .data import OUT
from functools import lru_cache
import pandas as pd

BASE = "item/report/definition/"
PAGES = [
    "Executive decision",
    "Task performance",
    "Cost and latency",
    "Routing economics",
]

PAPER, WHITE, INK, SLATE, BLUE, NAVY, GREY, RUST, LINE = [
    "#" + v
    for v in "F5F6F8 FFFFFF 17212E 536174 24539B 172F50 9AA7B8 B34B25 DDE2E8".split()
]
FONT = "Segoe UI"
BOLD = FONT + " Semibold"
STRATEGIES = {
    ARMS[key]: c
    for key, c in zip(("Policy", "120B", "20B", "Quality"), (BLUE, SLATE, RUST, NAVY))
}
ROLES = {
    "Frozen assignment": BLUE,
    "Reference": SLATE,
    "Reference + assignment": NAVY,
    "Other models": GREY,
}


def uid(s):
    return hashlib.sha256(s.encode()).hexdigest()[:20]


def lit(x):
    value = (
        ("true" if x else "false")
        if isinstance(x, bool)
        else str(x) + "D" if isinstance(x, int) else "'" + x.replace("'", "''") + "'"
    )
    return {"expr": {"Literal": {"Value": value}}}


def color(c):
    return {"solid": {"color": lit(c)}}


def obj(**props):
    return [{"properties": props}]


@lru_cache(maxsize=1)
def measure_keys():
    return {t: set(body) for t, body in measures().items()}


def field(table, k):
    kind = "Measure" if k in measure_keys()[table] else "Column"
    return {kind: {"Expression": {"SourceRef": {"Entity": table}}, "Property": k}}


CAPTIONS = {
    "task": "Task",
    "strategy": "Strategy",
    "candidate": "Model",
    "role": "Assignment",
    "assignment": "Selected model",
    "reason": "Decision reason",
    "Hit rate": "Accuracy",
    "USD per 1k": "USD / 1,000",
    "Extra per 1k": "Net extra errors / 1,000",
    "Decision": "Risk decision",
    "Worst bound": "95% upper loss",
    "Guardrail": "Highest risk task",
    "Gross rate": "Regression rate",
    "Downside": "No credit at $0.01 / 1,000",
    "Break even": "Break-even per error",
    "Pairs": "Prompts",
    "Both right": "Both correct",
    "Both wrong": "Both incorrect",
    "120B only": "120B only",
    "20B only": "20B only",
    "20B score": "GPT-OSS 20B",
    "120B score": "GPT-OSS 120B",
    "20B cap pp": "95% upper loss (pp)",
    "20B change": "20B change",
    "Rank": "Rank",
    "Quality": "Accuracy",
    "Total USD": "USD / 1,000",
    "USD per correct": "USD / correct",
    "Median s": "Median",
    "P95 s": "P95",
    "Compare Input USD": "Input",
    "Compare Output USD": "Output",
    "Compare Median s": "Median",
    "Compare P95 s": "P95",
    "Mix": "Original share",
    "Route saving": "Saved / 1,000",
    "Policy change": "Accuracy change",
    "component": "Effect",
    "penalty": "USD per error",
    "Policy curve": "Frozen policy",
    "20B curve": "Fixed 20B",
    "Policy impact": "Frozen policy",
    "20B impact": "Fixed 20B",
}


def source(table, key):
    return key.split(".", 1) if "." in key else (table, key)


def binding(table, key):
    t, k = source(table, key)
    name = CAPTIONS.get(k, k)
    return dict(
        field=field(t, k), queryRef=t + "." + k, nativeQueryRef=name, displayName=name
    )


def series(table, key, palette):
    return [
        dict(
            selector={
                "data": [
                    {
                        "scopeId": {
                            "Comparison": {
                                "ComparisonKind": 0,
                                "Left": field(table, key),
                                "Right": lit(label)["expr"],
                            }
                        }
                    }
                ]
            },
            properties={"fill": color(c)},
        )
        for label, c in palette.items()
    ]


def navigation():
    result = {"layout": obj(orientation=lit(2), cellPadding=lit(4))}
    for state, bg, fg in [
        ("default", WHITE, SLATE),
        ("selected", NAVY, WHITE),
        ("hover", BLUE, WHITE),
    ]:
        for k, props in [
            ("text", dict(fontFamily=lit(BOLD), fontSize=lit(12), fontColor=color(fg))),
            ("fill", dict(show=lit(True), fillColor=color(bg), transparency=lit(0))),
            ("outline", dict(show=lit(False))),
        ]:
            result.setdefault(k, []).append(
                dict(selector={"id": state}, properties=props)
            )
    return result


def declines_only():
    # Keep this filter local to the exception table, including under task selection.
    col = {
        "Column": {
            "Expression": {"SourceRef": {"Source": "t"}},
            "Property": "small_loss_pp",
        }
    }
    return {
        "filters": [
            {
                "name": uid("declines"),
                "field": field("Tasks", "small_loss_pp"),
                "type": "Advanced",
                "filter": {
                    "Version": 2,
                    "From": [{"Name": "t", "Entity": "Tasks", "Type": 0}],
                    "Where": [
                        {
                            "Condition": {
                                "Comparison": {
                                    "ComparisonKind": 1,
                                    "Left": col,
                                    "Right": lit(0)["expr"],
                                }
                            }
                        }
                    ],
                },
            }
        ]
    }


def single_choice(table, key, value):
    # Persist the initial selection as well as defining the cleared state in DAX.
    column = {"Column": {"Expression": {"SourceRef": {"Source": "s"}}, "Property": key}}
    return {
        "filter": {
            "Version": 2,
            "From": [{"Name": "s", "Entity": table, "Type": 0}],
            "Where": [
                {
                    "Condition": {
                        "In": {
                            "Expressions": [column],
                            "Values": [[{"Literal": {"Value": value}}]],
                        }
                    }
                }
            ],
        }
    }


class Page:
    def __init__(self, index, note, filters):
        self.name = uid(PAGES[index])
        self.table = ["Strategies", "Tasks", "Pool", "Tasks"][index]
        self.path = REPORT / "pages" / self.name
        self.ids = []
        self.interactions = []
        self.add("pageNavigator", "", (24, 12, 1540, 46), {}, navigation())
        self.add(
            "actionButton",
            "",
            (1576, 12, 160, 46),
            {},
            {
                "text": obj(
                    show=lit(True),
                    text=lit("Clear filters"),
                    fontSize=lit(11),
                    fontFamily=lit(BOLD),
                    fontColor=color(BLUE),
                ),
                "icon": obj(show=lit(False)),
                "outline": obj(show=lit(False)),
            },
            link=obj(show=lit(True), type=lit("ClearAllSlicers")),
        )
        self.headline = self.card(
            (24, 70, 1072 if len(filters) == 2 else 1392, 84),
            f"0{index+1}    /    {PAGES[index]}",
            note,
            NAVY,
            headline=True,
        )
        self.slicers = []
        for j, (label, key, initial) in enumerate(filters):
            t, k = source(self.table, key)
            objects = {
                "data": obj(mode=lit("Dropdown")),
                "header": obj(show=lit(False)),
                "items": obj(textSize=lit(11), fontColor=color(INK)),
                "selection": obj(
                    singleSelect=lit(False),
                    strictSingleSelect=lit(initial is not None),
                    selectAllCheckboxEnabled=lit(initial is None),
                ),
            }
            if initial:
                objects["general"] = obj(filter=single_choice(t, k, initial))
            self.slicers.append(
                self.add(
                    "slicer",
                    label,
                    (1428 - 320 * (len(filters) - 1 - j), 70, 308, 84),
                    {"Values": [key]},
                    objects,
                )
            )

    def add(
        self,
        kind,
        title,
        box,
        groups,
        objects,
        sort=None,
        link=None,
        headline=False,
        filters=None,
    ):
        num = len(self.ids) + 1
        name = uid(self.name + str(num))
        self.ids.append(name)
        x, y, w, h = box
        style = {
            "background": obj(show=lit(True), color=color(WHITE), transparency=lit(0)),
            "border": obj(show=lit(False)),
        }
        if link:
            style["visualLink"] = link
        if title:
            text = (
                {"expr": field(self.table, title[1:])}
                if title.startswith("@")
                else lit(title)
            )
            style["title"] = obj(
                show=lit(True),
                text=text,
                fontSize=lit(15 if headline else 12),
                fontFamily=lit(BOLD),
                fontColor=color(NAVY if headline else INK),
                alignment=lit("center" if kind == "card" and not headline else "left"),
            )
        visual = dict(visualType=kind, objects=objects, visualContainerObjects=style)
        if groups:
            query = {
                "queryState": {
                    role: {"projections": [binding(self.table, k) for k in keys]}
                    for role, keys in groups.items()
                    if keys
                }
            }
            if sort:
                query["sortDefinition"] = {
                    "sort": [
                        dict(
                            field=binding(self.table, sort.lstrip("-"))["field"],
                            direction=(
                                "Descending" if sort.startswith("-") else "Ascending"
                            ),
                        )
                    ]
                }
            visual.update(query=query, drillFilterOtherVisuals=True)
            style["visualTooltip"] = obj(show=lit(True))
        store(
            self.path / "visuals" / name / "visual.json",
            BASE + "visualContainer/2.4.0",
            name=name,
            position=dict(
                x=x, y=y, width=w, height=h, z=num * 1000, tabOrder=num * 1000
            ),
            visual=visual,
            **({"filterConfig": filters} if filters else {}),
        )
        return name

    def interact(self, source_id, targets, mode="NoFilter"):
        self.interactions.extend(
            dict(source=source_id, target=k, type=mode)
            for k in targets
            if k != source_id
        )

    def finish(self, index):
        # Retire obsolete visuals only within this generated page.
        for path in (self.path / "visuals").glob("*/visual.json"):
            if path.parent.name not in self.ids:
                path.unlink()
                path.parent.rmdir()
        store(
            self.path / "page.json",
            BASE + "page/2.0.0",
            name=self.name,
            displayName=PAGES[index],
            displayOption="FitToPage",
            width=1760,
            height=990,
            visualInteractions=self.interactions,
            objects={"background": obj(color=color(PAPER), transparency=lit(0))},
        )

    def card(self, box, title, key, ink, size=25, headline=False):
        labels = dict(
            fontFamily=lit(BOLD),
            fontSize=lit(14 if headline else size),
            color=color(ink),
            labelDisplayUnits=lit(1),
        )
        return self.add(
            "card",
            title,
            box,
            {"Values": [key]},
            {
                "labels": obj(**labels),
                "categoryLabels": obj(show=lit(False)),
                "wordWrap": obj(show=lit(True)),
            },
            headline=headline,
        )

    def cards(self, *items):
        self.kpis = [
            self.card((24 + 431 * j, 166, 419, 98), title, key, c)
            for j, (title, key, c) in enumerate(items)
        ]

    def grid(self, box, title, cols, sort, pad=4, filters=None):
        widths = dict(cols)
        assert sum(widths.values()) <= box[2] - 30
        return self.add(
            "tableEx",
            title,
            box,
            {"Values": list(widths)},
            {
                "total": obj(totals=lit(False)),
                "grid": obj(
                    gridVertical=lit(False),
                    gridHorizontal=lit(True),
                    gridHorizontalColor=color(LINE),
                    rowPadding=lit(pad),
                ),
                "columnHeaders": obj(
                    fontSize=lit(11),
                    fontFamily=lit(BOLD),
                    fontColor=color(SLATE),
                    backColor=color(WHITE),
                    autoSizeColumnWidth=lit(False),
                ),
                "values": obj(
                    fontSize=lit(11),
                    fontFamily=lit(FONT),
                    fontColorPrimary=color(INK),
                    backColorPrimary=color(WHITE),
                    backColorSecondary=color(WHITE),
                ),
                "columnWidth": [
                    dict(
                        properties={"value": lit(width)},
                        selector={"metadata": self.table + "." + k},
                    )
                    for k, width in cols
                ],
            },
            sort,
            filters=filters,
        )

    def chart(
        self,
        kind,
        box,
        title,
        category,
        values,
        colors,
        tips=(),
        sort=None,
        *,
        scatter=None,
        log=False,
        labels=None,
        zero=False,
    ):
        axis = dict(
            fontFamily=lit(FONT),
            fontSize=lit(10),
            labelColor=color(SLATE),
            showAxisTitle=lit(False),
        )
        cat = axis.copy()
        val = dict(**axis, gridlineColor=color(LINE), labelDisplayUnits=lit(1))
        roles = {"Category": [category] if category else [], "Tooltips": tips}
        data = [
            dict(
                selector={"metadata": self.table + "." + k},
                properties={"fill": color(c)},
            )
            for k, c in zip(values, colors)
        ]
        objects = {}
        if scatter:
            key, palette = scatter
            roles.update(Series=[key], X=[values[0]], Y=[values[1]])
            data = series(self.table, key, palette)
            cat.update(
                logAxisScale=lit(log),
                labelDisplayUnits=lit(1),
                labelPrecision=lit(4),
                gridlineColor=color(LINE),
                showAxisTitle=lit(True),
                titleText=lit(
                    "Estimated USD per 1,000" + (" (log scale)" if log else "")
                ),
            )
            val.update(
                showAxisTitle=lit(True),
                titleText=lit("Accuracy" if category else "Weighted accuracy"),
            )
            objects["categoryLabels"] = obj(show=lit(False))
            objects["fillPoint"] = obj(style=lit("Fill only"))
        else:
            roles["Y"] = values
            if kind == "lineChart":
                cat.update(
                    axisType=lit("Scalar"),
                    labelDisplayUnits=lit(1),
                    labelPrecision=lit(4),
                    showAxisTitle=lit(True),
                    titleText=lit("Hypothetical USD per additional error"),
                )
                val["labelPrecision"] = lit(3)
                objects["lineStyles"] = [
                    dict(
                        selector=d["selector"],
                        properties=dict(
                            strokeWidth=lit(2),
                            lineStyle=lit("dashed" if i == 2 else "solid"),
                        ),
                    )
                    for i, d in enumerate(data)
                ]
            else:
                cat.update(innerPadding=lit(26), maxMarginFactor=lit(40))
                if labels is not None:
                    objects["labels"] = obj(
                        show=lit(True),
                        labelDisplayUnits=lit(1),
                        labelPrecision=lit(labels),
                        fontSize=lit(10),
                    )
            if category == "strategy":
                data = series(self.table, category, STRATEGIES)
                val.update(start=lit(0), labelPrecision=lit(3))
            if zero:
                objects["y1AxisReferenceLine"] = [
                    dict(
                        selector={"id": "0"},
                        properties=dict(
                            show=lit(True),
                            value=lit(0),
                            lineColor=color(SLATE),
                            transparency=lit(0),
                            style=lit("solid"),
                        ),
                    )
                ]
        objects.update(
            categoryAxis=obj(**cat),
            valueAxis=obj(**val),
            dataPoint=data,
            legend=obj(
                show=lit(bool(scatter) or len(values) > 1),
                position=lit("Top"),
                showTitle=lit(False),
                fontSize=lit(10),
                labelColor=color(SLATE),
            ),
        )
        return self.add(kind, title, box, roles, objects, sort)


MULTI = ("Binary tasks", "task", None)


def executive():
    p = Page(
        0,
        "Readout",
        [
            ("Training mix · Tasks", "task", None),
            ("Loss tolerance · Default 2 pp", "Tolerance.points", "2L"),
        ],
    )
    p.cards(
        ("Estimated spend reduction", "Spend reduction", BLUE),
        ("Policy accuracy", "Policy accuracy", NAVY),
        ("Accuracy vs 120B", "Policy gain", BLUE),
        ("Rerouted · Training mix", "Rerouted share", NAVY),
    )
    tips = [
        "Requests",
        "Coverage",
        "Accuracy change",
        "Extra per 1k",
        "Guardrail",
        "Worst bound",
        "Decision",
    ]
    log = pd.read_csv(OUT / "pairs.csv").cost_k.gt(0).all()
    scatter = p.chart(
        "scatterChart",
        (24, 276, 918, 414),
        "Cost and accuracy · Selected training mix",
        None,
        ["USD per 1k", "Hit rate"],
        [],
        tips,
        scatter=("strategy", STRATEGIES),
        log=bool(log),
    )
    bar = p.chart(
        "barChart",
        (954, 276, 782, 414),
        "Estimated spend per 1,000 requests",
        "strategy",
        ["USD per 1k"],
        [],
        [
            "Hit rate",
            "Saved per 1k",
            "Gross rate",
            "Recovered",
            "Downside",
            "Break even",
        ],
        "USD per 1k",
        labels=5,
    )
    table = p.grid(
        (24, 702, 1712, 264),
        "Decision vs GPT-OSS 120B   /   Each task must meet the 95% upper loss limit",
        [
            ("strategy", 267),
            ("Hit rate", 160),
            ("USD per 1k", 190),
            ("Accuracy change", 207),
            ("Extra per 1k", 248),
            ("Worst bound", 196),
            ("Decision", 392),
        ],
        "USD per 1k",
        9,
    )
    p.interact(p.slicers[1], p.kpis + [bar, p.slicers[0]])
    p.interact(p.slicers[0], [p.slicers[1]])
    for v in [scatter, bar, table]:
        p.interact(v, [p.headline] + p.slicers + p.kpis)
        p.interact(v, [scatter, bar, table], "DataFilter")
    p.finish(0)


def performance():
    p = Page(1, "Pair note", [MULTI])
    p.cards(
        ("Matched prompts", "Pairs", NAVY),
        ("Both correct", "Both right", NAVY),
        ("Regressions · 120B only", "120B only", RUST),
        ("Recoveries · 20B only", "20B only", BLUE),
    )
    acc = p.chart(
        "clusteredBarChart",
        (24, 276, 553, 452),
        "Accuracy on matched prompts",
        "task",
        ["120B score", "20B score"],
        [GREY, NAVY],
        ["Pairs", "20B change"],
        "task",
    )
    delta = p.chart(
        "barChart",
        (589, 276, 520, 452),
        "Accuracy change · 20B minus 120B (pp)",
        "task",
        ["Gain", "Decline"],
        [BLUE, RUST],
        ["20B cap pp", "Pairs"],
        "task",
        zero=True,
    )
    outcome = p.chart(
        "barChart",
        (1121, 276, 615, 452),
        "Observed outcomes by task",
        "task",
        ["Both right", "20B only", "120B only", "Both wrong"],
        [NAVY, BLUE, RUST, GREY],
        ["Pairs"],
        "task",
    )
    exc = p.grid(
        (24, 740, 984, 226),
        "@Exceptions title",
        [("task", 274), ("Pairs", 147), ("20B change", 211), ("20B cap pp", 300)],
        "20B change",
        4,
        filters=declines_only(),
    )
    f1 = p.card(
        (1020, 740, 716, 226),
        "SQuAD mean F1 · Outside binary task filters",
        "SQuAD result",
        NAVY,
        17,
    )
    for v in [acc, delta, outcome, exc]:
        p.interact(v, [acc, delta, outcome, exc], "DataFilter")
        p.interact(v, [f1, p.slicers[0]])
    p.interact(p.slicers[0], [f1])
    p.finish(1)


def exploration():
    p = Page(2, "Pool note", [("One task · Default GSM8K", "Focus.task", "'GSM8K'")])
    log = (
        pd.read_csv(OUT / "test_models.csv")
        .query("metric != 'f1_score'")
        .cost_k.gt(0)
        .all()
    )
    scatter = p.chart(
        "scatterChart",
        (24, 166, 978, 464),
        "Cost and accuracy · All candidates",
        "candidate",
        ["Total USD", "Quality"],
        [],
        [
            "Median s",
            "P95 s",
            "USD per correct",
            "Sample",
            "Rank",
            "Input USD",
            "Output USD",
        ],
        scatter=("role", ROLES),
        log=bool(log),
    )
    rank = p.grid(
        (1014, 166, 722, 800),
        "Test accuracy rank   /   Blank cost per correct means no successes",
        [
            ("Rank", 68),
            ("candidate", 211),
            ("Quality", 110),
            ("Total USD", 132),
            ("USD per correct", 161),
        ],
        "Rank",
        7,
    )
    costs = p.chart(
        "barChart",
        (24, 642, 483, 324),
        "USD / 1,000 · Cheapest four + route and 120B",
        "candidate",
        ["Compare Input USD", "Compare Output USD"],
        [GREY, BLUE],
        sort="candidate",
    )
    times = p.chart(
        "clusteredBarChart",
        (519, 642, 483, 324),
        "Seconds · Cheapest four + route and 120B",
        "candidate",
        ["Compare Median s", "Compare P95 s"],
        [SLATE, NAVY],
        sort="candidate",
    )
    for v in [scatter, rank, costs, times]:
        p.interact(v, [p.headline, p.slicers[0]])
        p.interact(v, [scatter, rank, costs, times], "DataFilter")
    p.finish(2)


def economics():
    p = Page(
        3,
        "Exposure",
        [
            ("Tasks · Reweighted mix", "task", None),
            ("USD per error · Default $0.01", "Scenario.price", "0.01D"),
        ],
    )
    p.cards(
        ("Policy savings / 1,000", "Policy saving", BLUE),
        ("Policy regressions", "Lost", RUST),
        ("Policy recoveries", "Fixed", BLUE),
        ("@Parity title", "Fixed threshold", NAVY),
    )
    curve = p.chart(
        "lineChart",
        (24, 276, 880, 324),
        "Net benefit per 1,000 · Low penalties (USD)",
        "Curve.penalty",
        ["Policy curve", "20B curve", "Zero benefit"],
        [BLUE, RUST, SLATE],
        sort="Curve.penalty",
    )
    impact = p.chart(
        "clusteredBarChart",
        (916, 276, 820, 324),
        "@Impact title",
        "Impact.component",
        ["Policy impact", "20B impact"],
        [BLUE, RUST],
        sort="Impact.component",
        zero=True,
    )
    matrix = p.grid(
        (24, 612, 1712, 354),
        "Frozen assignments   /   Original training shares · Dashes indicate no change vs 120B",
        [
            ("task", 245),
            ("assignment", 277),
            ("Mix", 198),
            ("Policy change", 220),
            ("Route saving", 214),
            ("reason", 500),
        ],
        "-Route saving",
        2,
    )
    p.interact(p.slicers[1], p.kpis + [curve, matrix, p.slicers[0]])
    p.interact(p.slicers[0], [p.slicers[1]])
    p.interact(matrix, p.slicers)
    for v in [curve, impact]:
        p.interact(v, [p.headline, curve, impact, matrix] + p.slicers + p.kpis)
    p.interact(matrix, [curve, impact], "DataFilter")
    p.finish(3)


def render():
    measure_keys.cache_clear()
    generate()
    theme = dict(
        name="Research",
        dataColors=[BLUE, SLATE, NAVY, RUST, GREY],
        textClasses={
            "title": {"fontFace": BOLD, "fontSize": 12, "color": INK},
            "label": {"fontFace": FONT, "fontSize": 11, "color": SLATE},
        },
        background=PAPER,
        foreground=INK,
        tableAccent=BLUE,
        good=BLUE,
        neutral=SLATE,
        bad=RUST,
        maximum=BLUE,
        minimum=RUST,
        center=LINE,
    )
    path = REPORT.parent / "StaticResources/RegisteredResources/Research.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(theme, indent=2) + "\n")
    store(REPORT / "version.json", BASE + "versionMetadata/1.0.0", version="2.0.0")
    store(
        REPORT / "report.json",
        BASE + "report/2.1.0",
        themeCollection={
            "customTheme": dict(
                name="Research.json",
                reportVersionAtImport="5.57",
                type="RegisteredResources",
            )
        },
        resourcePackages=[
            dict(
                name="RegisteredResources",
                type="RegisteredResources",
                items=[
                    dict(name="Research.json", path="Research.json", type="CustomTheme")
                ],
            )
        ],
    )
    order = list(map(uid, PAGES))
    store(
        REPORT / "pages/pages.json",
        BASE + "pagesMetadata/1.0.0",
        pageOrder=order,
        activePageName=order[0],
    )
    for page_fn in (executive, performance, exploration, economics):
        page_fn()


if __name__ == "__main__":
    render()
