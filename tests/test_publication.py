"""Compare independent aggregate expectations with the report's actual bytes."""

import base64, json, re, unittest, tempfile, os, shutil
from pathlib import Path
import numpy as np, pandas as pd
from pypdf import PdfReader
from analysis import build, report, semantic, memo
from analysis.source import digest
from analysis.selection import FILE


def snapshot():
    data = {}
    for path in (semantic.MODEL / "tables").glob("*.tmdl"):
        source = path.read_text()
        names = re.findall(r"column '([^']+)'", source)
        blob = (
            source.split("Binary.FromText(")[1]
            .split(", BinaryEncoding")[0]
            .replace('"', "")
            .replace(" & ", "")
        )
        data[path.stem] = pd.DataFrame(
            json.loads(base64.b64decode(blob)), columns=names
        )
    return data


def context(data, page, choice):
    names = choice.split()
    d = data[["Strategies", "Tasks", "Pool", "Tasks"][page]]
    if page == 2:
        if choice == "all":
            names = ["gsm8k"]
        if len(names) != 1:
            return None
    if choice != "all" or page == 2:
        d = d[d.task_name.isin(names)]
    if d.empty:
        return None
    if page == 0:
        d = d[d.arm == "Policy"]
        return [
            d.n.sum(),
            *[
                np.average(d[k], weights=d.weight)
                for k in ["cost_k", "loss_pp", "extra_k"]
            ],
            d.n.sum() / d.eligible.sum(),
        ]
    if page == 1:
        return [
            d["small_" + k].sum()
            for k in ["both_correct", "recoveries", "regressions", "both_wrong"]
        ]
    if page == 2:
        return (
            d[d.model_name == "gemma-2-9b-it"][["score", "cost_k", "median_s", "p95_s"]]
            .iloc[0]
            .tolist()
        )
    e = (d.weight * d.small_loss_pp * 10).sum()
    return [
        d.regressions.sum(),
        d.recoveries.sum(),
        (d.weight * d.small_saving_k).sum() / e if e > 0 else None,
    ]


class Publication(unittest.TestCase):
    def test_snapshot(self):
        data = snapshot()
        for name, d in semantic.frames().items():
            pd.testing.assert_frame_equal(
                data[name], d.reset_index(drop=True), check_dtype=False, atol=1e-12
            )
        for i, (page, states) in enumerate(
            json.loads(Path("tests/expected.json").read_text()).items()
        ):
            self.assertEqual(page, report.PAGES[i])
            for state, values in states.items():
                actual = context(data, i, state)
                if values is None:
                    self.assertIsNone(actual)
                    continue
                for x, v in zip(actual, values, strict=True):
                    if v is None:
                        self.assertIsNone(x)
                    else:
                        self.assertAlmostEqual(x, v, places=7)

    def test_decision_measures(self):
        data = snapshot()
        strategies = data["Strategies"]
        self.assertEqual(strategies.groupby("strategy").size().tolist(), [12] * 4)
        model = semantic.measures()
        self.assertIn("[Policy verdict]", model["Strategies"]["Readout"][0])
        self.assertIn("[Decision]", model["Strategies"]["Policy verdict"][0])
        self.assertIn("[Worst bound] > [Limit pp]", model["Strategies"]["Decision"][0])
        self.assertIn(
            "DIVIDE(baseCost - routeCost, baseCost)",
            model["Strategies"]["Spend reduction"][0],
        )
        chosen = pd.read_csv("results/decisions.csv").set_index("task_name")
        arms = strategies.groupby("arm")
        for tasks in (chosen.index, ["gsm8k"], ["math"], ["gsm8k", "math"]):
            base, route = [
                arms.get_group(key).set_index("task_name").loc[tasks]
                for key in ("120B", "Policy")
            ]
            switched = chosen.loc[tasks].model_name.ne("gpt-oss-120b").astype(int)
            np.testing.assert_array_equal(route.rerouted, switched)
            weights = route.weight / route.weight.sum()
            saving = 1 - (weights @ route.cost_k) / (weights @ base.cost_k)
            self.assertAlmostEqual(
                weights @ route.saving_k, saving * (weights @ base.cost_k)
            )
            if len(tasks) == 12:
                self.assertEqual(
                    [f"{weights@v.accuracy:.2%}" for v in (base, route)],
                    ["76.57%", "77.34%"],
                )
                self.assertEqual(
                    [f"{weights@v.cost_k:.5f}" for v in (base, route)],
                    ["0.04661", "0.03037"],
                )
                self.assertEqual(f"{saving:.2%}", "34.85%")
                self.assertEqual(f"{weights@route.rerouted:.2%}", "11.01%")
                self.assertAlmostEqual(
                    weights @ (route.accuracy - base.accuracy) * 100, 0.77, places=2
                )
            elif tasks == ["math"]:
                self.assertEqual((saving, weights @ route.rerouted), (0, 0))
            elif tasks == ["gsm8k"]:
                self.assertAlmostEqual(weights @ route.accuracy, 0.744)
                self.assertEqual(weights @ route.rerouted, 1)
        quality = arms.get_group("Quality")
        self.assertLess(quality.loss_pp @ quality.weight, 0)
        self.assertGreater(quality.upper_pp.max(), 2)
        self.assertLess(quality.saving_k @ quality.weight, 0)

    def test_scenario_grid(self):
        data = snapshot()
        t = data["Tasks"]
        overall = pd.read_csv("results/overall.csv").set_index("arm")
        curve = data["Curve"].penalty
        self.assertTrue(curve.is_unique and curve.is_monotonic_increasing)
        self.assertIn(0.01, data["Scenario"].price.values)
        self.assertLessEqual(curve.diff().max(), 0.000010001)
        for arm, prefix in (("Policy", ""), ("20B", "small_")):
            row = overall.loc[arm]
            w = t.weight / t.weight.sum()
            cash = w @ t[prefix + "saving_k"]
            gross = 1000 * (w @ (t[prefix + "regressions"] / t.n))
            extra = 10 * (w @ t[prefix + "loss_pp"])
            self.assertAlmostEqual(cash - 0.01 * extra, row.net_cent_k)
            self.assertAlmostEqual(cash - 0.01 * gross, row.downside_k)
            self.assertAlmostEqual(cash, row.saving_k)
            self.assertAlmostEqual(extra, row.extra_k)
            line = cash - curve * extra
            if arm == "20B":
                self.assertEqual(f"{cash/extra:.6f}", "0.000596")
                self.assertGreater(line[curve == 0.00059].item(), 0)
                self.assertLess(line[curve == 0.0006].item(), 0)
            else:
                self.assertLess(extra, 0)
                self.assertTrue(line.gt(0).all())
                self.assertAlmostEqual(cash, 0.01624, places=5)
            dax = semantic.measures()["Tasks"]
            self.assertIn("'Curve'[penalty]", dax[arm + " curve"][0])
            self.assertNotIn("Scenario", dax[arm + " curve"][0])
            self.assertIn(f"cash - penaltyUSD * [{arm} gross]", dax[arm + " impact"][0])
            self.assertIn(f"-penaltyUSD * [{arm} extra]", dax[arm + " impact"][0])
        self.assertIn("[20B saving] > 0 && [20B extra] > 0", dax["Fixed threshold"][0])

    def test_candidates(self):
        data = snapshot()
        pool = data["Pool"]
        self.assertTrue(pool.cost_k.gt(0).all())
        self.assertEqual(pool.task_name.nunique(), 12)
        self.assertTrue(pool.loc[pool.score == 0, "per_correct"].isna().all())
        self.assertTrue(pool.loc[pool.score > 0, "per_correct"].gt(0.0000005).all())
        for task, group in pool.groupby("task_name"):
            self.assertEqual(group.candidate.nunique(), 18)
            self.assertEqual(len(group), 18)
            self.assertTrue(group.groupby("score").quality_rank.nunique().eq(1).all())
            picked = data["Tasks"].set_index("task_name").loc[task, "assignment"]
            self.assertEqual(
                group.loc[group.role.str.contains("assignment"), "candidate"].item(),
                picked,
            )
            self.assertEqual(
                set(group.loc[group["compare"] == 1, "candidate"]),
                set(group.nsmallest(4, "cost_k", keep="all").candidate)
                | {picked, "GPT-OSS 120B"},
            )
        for key in ("Quality", "Median s", "P95 s", "Rank", "USD per correct"):
            dax = semantic.measures()["Pool"][key][0]
            self.assertIn("HASONEVALUE('Pool'[model_name])", dax)
            self.assertIn("KEEPFILTERS('Pool'[task_name] = focusTask)", dax)
        for name, col, default in [
            ("Focus", "task", "GSM8K"),
            ("Scenario", "price", 0.01),
            ("Tolerance", "points", 2),
        ]:
            df = data[name]
            self.assertEqual(df.loc[df.display_order == 0, col].item(), default)

    def test_dashboard_roles(self):
        pages = semantic.REPORT / "pages"
        for i, page in enumerate(
            json.loads((pages / "pages.json").read_text())["pageOrder"]
        ):
            files = [
                json.loads(p.read_text())
                for p in (pages / page).glob("visuals/*/visual.json")
            ]
            ids = {f["name"] for f in files}
            interactions = json.loads((pages / page / "page.json").read_text())[
                "visualInteractions"
            ]
            for effect in interactions:
                self.assertIn(effect["source"], ids)
                self.assertIn(effect["target"], ids)
                self.assertNotEqual(effect["source"], effect["target"])
            self.assertEqual(
                len(interactions),
                len({(e["source"], e["target"]) for e in interactions}),
            )
            kinds = [f["visual"]["visualType"] for f in files]
            for kind in ("pageNavigator", "actionButton", "tableEx"):
                self.assertEqual(kinds.count(kind), 1)
            self.assertEqual(kinds.count("scatterChart"), int(i in (0, 2)))
            self.assertEqual(kinds.count("lineChart"), int(i == 3))
            self.assertEqual(kinds.count("card"), [5, 6, 1, 5][i])
            for f in files:
                v = f["visual"]
                k = v["visualType"]
                if k == "actionButton":
                    self.assertIn("ClearAllSlicers", str(v))
                if k in ("actionButton", "pageNavigator"):
                    continue
                roles = {
                    role: [p["queryRef"] for p in q["projections"]]
                    for role, q in v["query"]["queryState"].items()
                }
                self.assertTrue(roles)
                if k == "scatterChart":
                    self.assertEqual(
                        roles["Series"],
                        ["Strategies.strategy" if i == 0 else "Pool.role"],
                    )
                    self.assertEqual(
                        roles["X"],
                        ["Strategies.USD per 1k" if i == 0 else "Pool.Total USD"],
                    )
                    self.assertEqual(
                        roles["Y"],
                        ["Strategies.Hit rate" if i == 0 else "Pool.Quality"],
                    )
                    if i == 2:
                        self.assertEqual(roles["Category"], ["Pool.candidate"])
                        self.assertTrue(
                            {
                                "Pool.Median s",
                                "Pool.P95 s",
                                "Pool.USD per correct",
                            }.issubset(roles["Tooltips"])
                        )
                if k == "lineChart":
                    self.assertEqual(roles["Category"], ["Curve.penalty"])
                    self.assertEqual(
                        roles["Y"],
                        ["Tasks.Policy curve", "Tasks.20B curve", "Tasks.Zero benefit"],
                    )
                    scenario = next(x for x in files if "Scenario.price" in str(x))
                    self.assertIn(
                        dict(
                            source=scenario["name"], target=f["name"], type="NoFilter"
                        ),
                        interactions,
                    )
                if k == "card":
                    self.assertEqual(
                        v["objects"]["labels"][0]["properties"]["labelDisplayUnits"],
                        report.lit(1),
                    )
                if k == "tableEx" and i == 1:
                    self.assertIn("small_loss_pp", str(f["filterConfig"]))

    def test_model_types_and_dependencies(self):
        from graphlib import TopologicalSorter

        tables = semantic.frames()
        dax = semantic.measures()
        for table, frame in tables.items():
            body = (semantic.MODEL / "tables" / (table + ".tmdl")).read_text()
            types = dict(re.findall(r"column '([^']+)'\s+dataType: (\w+)", body))
            self.assertEqual(
                types,
                {
                    k: {"i": "int64", "O": "string", "f": "double"}[dt.kind]
                    for k, dt in frame.dtypes.items()
                },
            )
            graph = TopologicalSorter()
            for key, (expr, fmt, _) in dax[table].items():
                refs = re.findall(r"(?<!')\[([^\]]+)\]", expr)
                graph.add(key, *refs)
            self.assertEqual(set(graph.static_order()), set(dax[table]))
        for table, key, fmt in [
            ("Tasks", "Fixed threshold", semantic.UNIT),
            ("Strategies", "Policy gain", semantic.CHANGE),
            ("Strategies", "Spend reduction", semantic.PCT),
            ("Pool", "P95 s", semantic.SECONDS),
            ("Tasks", "Policy saving", semantic.USD),
        ]:
            self.assertEqual(dax[table][key][1], fmt)
            self.assertNotIn("FORMAT(", dax[table][key][0])

    def test_project(self):
        root = semantic.ROOT
        read = lambda p: json.loads(p.read_bytes())
        reportdir = (
            root / read(root / "ModelRouting.pbip")["artifacts"][0]["report"]["path"]
        )
        model = (
            reportdir
            / read(reportdir / "definition.pbir")["datasetReference"]["byPath"]["path"]
        )
        self.assertTrue((model / "definition.pbism").exists())
        pages = reportdir / "definition/pages"
        ids = read(pages / "pages.json")["pageOrder"]
        self.assertEqual(len(ids), 4)
        columns = {t: set(df.columns) for t, df in snapshot().items()}
        measures = semantic.measures()
        for t, exprs in measures.items():
            self.assertFalse(
                set(map(str.lower, exprs)) & set(map(str.lower, columns[t]))
            )
            for expr, _, doc in exprs.values():
                self.assertTrue(doc)
                for entity, k in re.findall(r"(?:'([a-zA-Z]+)')?\[([^\]]+)\]", expr):
                    self.assertIn(k, columns[entity] if entity else exprs)
        for i, name in enumerate(ids):
            path = pages / name
            page = read(path / "page.json")
            self.assertEqual(page["displayName"], report.PAGES[i])
            boxes = []
            for file in path.glob("visuals/*/visual.json"):
                v = read(file)
                p = v["position"]
                x = p["x"]
                y = p["y"]
                w = x + p["width"]
                h = y + p["height"]
                self.assertTrue(
                    0 <= x < w <= page["width"] and 0 <= y < h <= page["height"]
                )
                for l, u, r, b in boxes:
                    self.assertTrue(x >= r or y >= b or h <= u or w <= l)
                boxes.append((x, y, w, h))
                visual = v["visual"]
                if visual["visualType"] == "tableEx":
                    widths = [
                        int(col["properties"]["value"]["expr"]["Literal"]["Value"][:-1])
                        for col in visual["objects"]["columnWidth"]
                    ]
                    self.assertLess(sum(widths), p["width"])
                if visual["visualType"] in {"pageNavigator", "actionButton"}:
                    self.assertNotIn("query", visual)
                    continue
                for group in visual["query"]["queryState"].values():
                    for proj in group["projections"]:
                        kind, field = next(iter(proj["field"].items()))
                        t = field["Expression"]["SourceRef"]["Entity"]
                        self.assertIn(
                            field["Property"],
                            (measures if kind == "Measure" else columns)[t],
                        )
            self.assertGreaterEqual(len(boxes), 3)

    def test_memo_workbook_readme(self):
        build.workbook()
        pdf = PdfReader("reports/decision.pdf")
        self.assertEqual(len(pdf.pages), 2)
        body = pdf.pages[0].extract_text()
        readme = Path("README.md").read_text()
        for v in pd.read_csv("results/overall.csv").itertuples():
            for s in (body, readme):
                self.assertIn(f"{v.cost_k:.5f}", s)
                self.assertIn(f"{v.accuracy:.2%}", s)
        for md in [Path("README.md"), *Path("docs").glob("*.md")]:
            for link in re.findall(r"\]\(([^)]+)\)", md.read_text()):
                if not link.startswith(("https://", "#")):
                    self.assertTrue((md.parent / link).exists(), link)

    def test_regeneration(self):
        root = Path.cwd()
        before = build.images()
        policy = digest(FILE)
        with tempfile.TemporaryDirectory() as folder:
            try:
                os.chdir(folder)
                shutil.copytree(root / "results", "results")
                Path("reports").mkdir()
                report.render()
                memo.render()
                self.assertEqual(
                    {p for p in Path("powerbi").rglob("*") if p.is_file()},
                    {
                        p.relative_to(root)
                        for p in (root / "powerbi").rglob("*")
                        if p.is_file() and ".pbi" not in p.parts
                    },
                )
                for p in [*Path("powerbi").rglob("*"), Path("reports/decision.pdf")]:
                    if p.is_file():
                        self.assertEqual(digest(p), digest(root / p), str(p))
                self.assertFalse(build.images())
            finally:
                os.chdir(root)
        build.protect(before)
        self.assertEqual(digest(FILE), policy)
