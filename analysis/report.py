"""Generate native PBIR pages and the linked aggregate import model."""

import json, hashlib
from .semantic import generate, REPORT, store, measures
from .data import OUT
import pandas as pd

BASE = "item/report/definition/"
PAGES = [
    "Executive decision",
    "Task performance",
    "Cost and latency",
    "Routing economics",
]
PAPER, INK, SLATE, BLUE, RUST, LINE = [
    "#" + v for v in "FCFBF7 20242B 586574 24539B B34B25 DADDE1".split()
]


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


def field(table, k):
    kind = "Measure" if k in measures()[table] else "Column"
    return {kind: {"Expression": {"SourceRef": {"Entity": table}}, "Property": k}}


CAPTIONS = {
    "task_name": "Task",
    "arm": "Strategy",
    "points": "Limit in pp",
    "model_name": "Model",
    "reason": "Decision",
    "USD per 1k": "USD / 1k",
    "Extra per 1k": "Extra / 1k",
    "Saved per 1k": "Saved / 1k",
    "Downside": "Stress / 1k",
    "20B parity": "20B parity USD",
    "Break even": "Parity USD",
}


def visual(page, num, kind, title, box, table, groups, sort=None):
    name = uid(page + str(num))
    x, y, w, h = box
    objects = {}
    container = {
        "title": obj(
            show=lit(True),
            text=lit(title),
            fontSize=lit(14),
            fontColor=color(INK),
            bold=lit(True),
        ),
        "background": obj(show=lit(True), color=color(PAPER), transparency=lit(0)),
        "visualTooltip": obj(show=lit(True)),
    }
    if kind == "tableEx":
        objects = {
            "total": obj(totals=lit(False)),
            "grid": obj(
                gridVertical=lit(False),
                gridHorizontal=lit(True),
                gridHorizontalColor=color(LINE),
                rowPadding=lit(6),
            ),
            "columnHeaders": obj(
                fontSize=lit(11),
                fontColor=color(SLATE),
                backColor=color(PAPER),
                autoSizeColumnWidth=lit(False),
            ),
            "values": obj(
                fontSize=lit(11),
                fontColorPrimary=color(INK),
                backColorPrimary=color(PAPER),
                backColorSecondary=color(PAPER),
            ),
            "columnWidth": [],
        }
        keys = groups["Values"]
        widths = {
            "task_name": 165,
            "model_name": 265 if table == "Pool" else 182,
            "reason": 216,
            "arm": 125,
            "Rank": 78,
            "Sample": 86,
            "Pairs": 78,
            "USD per correct": 158,
        }
        room = w - 50 - sum(widths[k] for k in keys if k in widths)
        each = room // max(1, sum(k not in widths for k in keys))
        for k in keys:
            objects["columnWidth"].append(
                {
                    "properties": {"value": lit(widths.get(k, each))},
                    "selector": {"metadata": table + "." + k},
                }
            )
    if kind == "card":
        objects = {
            "labels": obj(
                fontSize=lit(19), labelDisplayUnits=lit(0), color=color(BLUE)
            ),
            "categoryLabels": obj(show=lit(False)),
        }
    if kind == "slicer":
        objects = {
            "data": obj(mode=lit("Dropdown")),
            "header": obj(show=lit(False)),
            "selection": obj(
                singleSelect=lit(False), selectAllCheckboxEnabled=lit(False)
            ),
        }
    if kind == "barChart":
        objects = {
            "labels": obj(
                show=lit(True), labelDisplayUnits=lit(0), labelPrecision=lit(5)
            ),
            "dataPoint": obj(defaultColor=color(BLUE)),
            "valueAxis": obj(show=lit(False)),
        }
    query = {
        "queryState": {
            role: {
                "projections": [
                    dict(
                        field=field(table, k),
                        queryRef=table + "." + k,
                        nativeQueryRef=CAPTIONS.get(k, k),
                        displayName=CAPTIONS.get(k, k),
                    )
                    for k in keys
                ]
            }
            for role, keys in groups.items()
        }
    }
    if sort:
        query["sortDefinition"] = {
            "sort": [dict(field=field(table, sort), direction="Ascending")]
        }
    store(
        REPORT / "pages" / page / "visuals" / name / "visual.json",
        BASE + "visualContainer/2.4.0",
        name=name,
        position=dict(x=x, y=y, z=num * 1000, width=w, height=h, tabOrder=num * 1000),
        visual=dict(
            visualType=kind,
            query=query,
            objects=objects,
            visualContainerObjects=container,
            drillFilterOtherVisuals=True,
        ),
    )


def render():
    generate()
    theme = dict(
        name="Research",
        dataColors=[BLUE, RUST, SLATE, INK, LINE],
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
    for i, page in enumerate(order):
        store(
            REPORT / "pages" / page / "page.json",
            BASE + "page/2.0.0",
            name=page,
            displayName=PAGES[i],
            displayOption="FitToPage",
            width=1520,
            height=900,
            objects={"background": obj(color=color(PAPER), transparency=lit(0))},
        )
        table = ["Strategies", "Tasks", "Pool", "Tasks"][i]
        visual(
            page,
            1,
            "card",
            f"0{i+1}    /    " + PAGES[i],
            (30, 18, 850 if i == 0 else 1090, 100),
            table,
            {"Values": [["Readout", "Pair note", "Pool note", "Exposure"][i]]},
        )
        visual(
            page,
            2,
            "slicer",
            "Task  /  "
            + ("choose one" if i == 2 else "training mix" if i == 0 else "binary only"),
            (900 if i == 0 else 1150, 18, 300 if i == 0 else 335, 100),
            "Focus" if i == 2 else table,
            {"Values": ["task_name"]},
        )

        def grid(j, title, y, h, cols, sort):
            visual(
                page,
                j,
                "tableEx",
                title,
                (30, y, 1460, h),
                table,
                {"Values": cols.split("|")},
                sort,
            )

        if i == 0:
            visual(
                page,
                3,
                "slicer",
                "Loss limit  /  default 2 pp",
                (1220, 18, 265, 100),
                "Tolerance",
                {"Values": ["points"]},
            )
            grid(
                4,
                "Same requests in every row    /    Positive loss means lower accuracy than GPT-OSS 120B",
                135,
                246,
                "arm|Requests|Coverage|USD per 1k|Hit rate|Loss pp|Extra per 1k|Decision",
                "arm",
            )
            visual(
                page,
                5,
                "barChart",
                "Estimated inference USD per 1,000 requests",
                (30, 402, 1460, 245),
                table,
                {
                    "Category": ["arm"],
                    "Y": ["USD per 1k"],
                    "Tooltips": ["Hit rate", "Extra per 1k", "Coverage"],
                },
                "USD per 1k",
            )
            grid(
                6,
                "Risk per 1,000    /    Stress charges $0.01 per regression with no recovery credit. Parity applies only to savings with extra errors.",
                660,
                225,
                "arm|Gross rate|Recovered|Saved per 1k|Downside|Break even",
                "arm",
            )
        elif i == 1:
            grid(
                3,
                "GPT-OSS matched outcomes    /    20B only means a recovery. 120B only means a regression. Cap is the 95% upper loss bound.",
                141,
                578,
                "task_name|Pairs|120B score|20B score|Both right|20B only|120B only|Both wrong|20B loss pp|20B cap pp",
                "task_name",
            )
            f = (
                pd.read_csv(OUT / "test_models.csv")
                .query("task_name=='squad'")
                .set_index("model_name")
            )
            visual(
                page,
                4,
                "card",
                f"Separate metric    /    SQuAD mean F1 on 50 prompts, outside the task filter     •     20B   {f.loc['gpt-oss-20b','score']:.4f}     /     120B   {f.loc['gpt-oss-120b','score']:.4f}",
                (30, 737, 1460, 130),
                table,
                {"Values": ["Turnover"]},
            )
        elif i == 2:
            grid(
                3,
                "All 18 models    /    USD per 1,000 except USD per correct answer. Blank means zero correct. Times in seconds. Default task is GSM8K.",
                135,
                746,
                "model_name|Sample|Quality|Rank|Input USD|Output USD|Total USD|USD per correct|Median s|P95 s",
                "Rank",
            )
        else:
            grid(
                3,
                "Frozen assignment    /    Original training share, 2 pp loss limit and task savings in USD per 1,000. Stress charges $0.01 per regression.",
                135,
                550,
                "task_name|model_name|reason|Mix|Route loss pp|Cap pp|Lost|Fixed|Route saving|Stress USD",
                "task_name",
            )
            visual(
                page,
                4,
                "card",
                "Fixed 20B    /    Savings disappear at this penalty. The frozen route has no net error increase.",
                (30, 705, 1460, 158),
                table,
                {"Values": ["Parity note"]},
            )


if __name__ == "__main__":
    render()
