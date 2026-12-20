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
                for p in [*Path("powerbi").rglob("*"), Path("reports/decision.pdf")]:
                    if p.is_file():
                        self.assertEqual(digest(p), digest(root / p), str(p))
                self.assertFalse(build.images())
            finally:
                os.chdir(root)
        build.protect(before)
        self.assertEqual(digest(FILE), policy)
