"""Recompute summaries, render publications and preserve frozen inputs."""

from pathlib import Path
from zipfile import ZipFile
from xml.etree import ElementTree as ET
import math, pandas as pd
from .source import digest
from .selection import FILE, load
from .evaluate import run
from . import memo, report

CAPTURES = (
    "01-executive-decision",
    "02-task-performance",
    "03-cost-and-latency",
    "04-routing-economics",
)


def images(root=Path(".")):
    allowed = {f"assets/powerbi/{k}.png" for k in CAPTURES}
    result = {}
    for p in root.rglob("*"):
        path = p.relative_to(root)
        if any(s.startswith(".") for s in path.parts):
            continue
        if path.suffix.lower() in {
            ".jpg",
            ".jpeg",
            ".png",
            ".svg",
            ".gif",
            ".webp",
            ".bmp",
            ".tiff",
            ".ico",
            ".avif",
        }:
            if path.as_posix() not in allowed:
                raise ValueError("Unapproved image")
            result[path.as_posix()] = digest(p)
    return result


def protect(before, root=Path(".")):
    if images(root) != before:
        raise ValueError("Image set changed")


def workbook():
    # The editable workbook is a versioned source document. Keep it intact and
    # require all its matched inputs and default caches to agree with this run.
    with ZipFile("reports/scenario.xlsx") as book:
        assert not any("media/" in k for k in book.namelist())
        sheets = [
            ET.fromstring(book.read(f"xl/worksheets/sheet{i}.xml")) for i in (1, 2)
        ]
        a, b = [
            {c.get("r"): c.findtext("{*}v") for c in s.findall(".//{*}c")}
            for s in sheets
        ]
        assert len(sheets[0].findall(".//{*}dataValidation")) == 4
        assert a["B8"] == "Valid" and a["H12"] == "Within" and a["H13"] == "Above"
        assert (a["B4"], a["B5"], a["B6"]) == ("100000", "0.01", "0.02")

        def eq(row, keys, values):
            for k, v in zip(keys, values, strict=True):
                if not math.isclose(float(row[k]), v, abs_tol=1e-9):
                    raise ValueError(f"Workbook mismatch in {k}")

        d = pd.read_csv("results/pairs.csv")
        for i, (name, x) in enumerate(d.groupby("task_name")):
            assert name == b["A" + str(4 + i)] == a["A" + str(15 + i)]
            r, p, m = [x[x.arm == arm].iloc[0] for arm in ("120B", "Policy", "20B")]
            eq(
                b,
                [k + str(4 + i) for k in "BCDEFGH"],
                [
                    r.weight,
                    r.cost_k,
                    p.cost_k,
                    m.cost_k,
                    p.regressions_rate,
                    m.regressions_rate,
                    r.n,
                ],
            )
            eq(
                a,
                [k + str(15 + i) for k in "BCDEF"],
                [
                    r.weight,
                    p.loss_pp / 100,
                    m.loss_pp / 100,
                    p.upper_pp / 100,
                    m.upper_pp / 100,
                ],
            )
        for i, arm in enumerate(["120B", "Policy", "20B"]):
            v = pd.read_csv("results/overall.csv").set_index("arm").loc[arm]
            eq(
                a,
                [k + str(11 + i) for k in "BCDEF"],
                [
                    100 * x
                    for x in [v.cost_k, v.saving_k, v.gross_k, v.extra_k, v.net_cent_k]
                ],
            )
            if arm == "20B":
                eq(a, ["G13"], [v.break_even])
            if arm == "Policy":
                eq(a, ["B30"], [100 * v.downside_k])


def build():
    before = images()
    load()
    sha = digest(FILE)
    run()
    workbook()
    memo.render()
    report.render()
    protect(before)
    if digest(FILE) != sha:
        raise ValueError("Policy changed")
    print(
        "Matched summaries, workbook, memo and semantic snapshot verified against policy",
        sha,
    )


if __name__ == "__main__":
    build()
