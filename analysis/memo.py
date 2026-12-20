"""Render the two-page investment decision directly from holdout summaries."""

from reportlab.pdfgen.canvas import Canvas
from reportlab.lib.colors import HexColor
from reportlab.lib.utils import simpleSplit
import pandas as pd
from .data import OUT

INK, SLATE, BLUE, RUST, LINE, PAPER = [
    "#" + v for v in "20242B 586574 24539B B34B25 DADDE1 FCFBF7".split()
]


def render():
    a = pd.read_csv(OUT / "overall.csv").set_index("arm")
    d = pd.read_csv(OUT / "decisions.csv")
    g = d[d.task_name == "gsm8k"].iloc[0]
    p, b, m = a.loc["Policy"], a.loc["120B"], a.loc["20B"]
    c = Canvas("reports/decision.pdf", pagesize=(612, 792), invariant=True)
    c.setTitle("AI Model Cost, Quality & Routing Analysis | Decision memo")
    c.setAuthor("")

    def text(x, y, t, size=10, color=INK, bold=False, right=False):
        c.setFillColor(HexColor(color))
        c.setFont("Helvetica-Bold" if bold else "Helvetica", size)
        (c.drawRightString if right else c.drawString)(x, 792 - y, str(t))

    def rule(y, x=40, w=532, color=LINE):
        c.setStrokeColor(HexColor(color))
        c.setLineWidth(0.7)
        c.line(x, 792 - y, x + w, 792 - y)

    def body(y, s, width=528, x=40, size=11):
        for line in simpleSplit(s, "Helvetica", size, width):
            text(x, y, line, size)
            y += 15
        return y

    def page(n, title):
        c.setFillColor(HexColor(PAPER))
        c.rect(0, 0, 612, 792, fill=1, stroke=0)
        text(40, 36, "MODEL ECONOMICS     /     HOLDOUT REVIEW", 9, BLUE, True)
        text(572, 36, f"POLICY   01      /      {n} OF 2", 9, SLATE, True, True)
        rule(48)
        text(40, 84, title, 23, INK, True)
        rule(746)
        text(
            40,
            763,
            "Source   /   ulab-ai/xRouteBench    ea4b6e1    •    Recorded runs and benchmark token prices",
            9,
            SLATE,
        )

    def row(y, xs, vals, head=False, focus=False):
        for i, (x, t) in enumerate(zip(xs, vals)):
            text(
                x,
                y,
                t,
                9 if head else 10,
                SLATE if head else BLUE if focus else INK,
                head or focus,
                i > 0,
            )
        rule(y + 7)

    page(1, "Pilot Gemma on GSM8K only")
    body(
        110,
        f"Keep GPT-OSS 120B on the other 11 binary tasks. At the training mix, switching {p.switched:.1%} of requests saves ${p.saving_k:.5f} per 1,000 ({p.saving_k/b.cost_k:.1%}) and lifts accuracy by {-p.loss_pp:.2f} percentage points. The median wait rises by {p.median_s-b.median_s:.2f} seconds.",
    )
    text(40, 184, "What changes across 3,679 matched requests?", 15, INK, True)
    xs = [40, 216, 302, 384, 478, 570]
    row(
        209,
        xs,
        ["Strategy", "USD / 1,000", "Accuracy", "Loss, pp", "Median, s", "P95, s"],
        True,
    )
    for i, (k, name) in enumerate(
        [
            ("120B", "GPT-OSS 120B"),
            ("Policy", "Frozen routing"),
            ("20B", "GPT-OSS 20B"),
            ("Quality", "Cogito v2.1 671B"),
        ]
    ):
        v = a.loc[k]
        row(
            232 + 23 * i,
            xs,
            [
                name,
                f"${v.cost_k:.5f}",
                f"{v.accuracy:.2%}",
                f"{v.loss_pp:.2f}",
                f"{v.median_s:.2f}",
                f"{v.p95_s:.2f}",
            ],
            focus=k == "Policy",
        )
    body(
        328,
        "All arms cover 100% of binary holdout prompts. Negative loss means improvement over 120B. Cogito had the highest development accuracy. Timing reflects the recorded environment.",
        size=10,
    )
    text(40, 383, "How much does one more mistake cost?", 15, INK, True)
    body(
        404,
        f"Fixed 20B saves ${m.saving_k:.5f} but adds {m.extra_k:.2f} errors per 1,000. At ${m.break_even:.6f} per extra error its savings disappear. Routing reduces net errors by {-p.extra_k:.2f}, so it has no positive break-even penalty.",
    )
    # Plot net benefit as the common price of an error increases.
    X = lambda v: 98 + 350 * v / 0.002
    Y = lambda v: 526 - 760 * v
    for v in [0.04, 0, -0.04, -0.08]:
        rule(Y(v), 98, 350, SLATE if v == 0 else LINE)
        text(89, Y(v) + 3, f"{v:+.2f}", 9, SLATE, False, True)
    text(40, 464, "Net benefit in USD per 1,000", 10, SLATE, True)
    for v in [0, 0.0005, 0.001, 0.0015, 0.002]:
        text(X(v) - 12, 613, f"${v:.4f}", 9, SLATE)
    for v, label, color in [(m, "Fixed 20B", RUST), (p, "Routing", BLUE)]:
        end = v.saving_k - 0.002 * v.extra_k
        c.setStrokeColor(HexColor(color))
        c.setLineWidth(2)
        c.line(X(0), 792 - Y(v.saving_k), X(0.002), 792 - Y(end))
        text(458, Y(end) + 3, label, 10, color, True)
    text(
        98,
        632,
        "Hypothetical USD per error, with equal credit for each recovery",
        10,
        SLATE,
    )
    text(40, 669, "The risk behind the average", 14, RUST, True)
    body(
        690,
        f"Routing loses {p.regressions:.0f} correct answers and recovers {p.recoveries:.0f} on the actual holdout. If regressions cost one cent each and recoveries earn no credit, the weighted benefit turns into a loss of ${-p.downside_k:.5f} per 1,000. Check the severity of the lost answers before expanding.",
    )
    c.showPage()
    page(2, "One switch clears the quality limit")
    body(
        110,
        f"Gemma 2 9B scored {g.accuracy:.1%} versus 67.4% for 120B on 500 GSM8K prompts. Its upper loss bound was {g.upper_pp:.2f} points, below the 2-point limit. Median time rose from 4.00 to 5.13 seconds while P95 fell from 10.79 to 8.85 seconds.",
    )
    xs = [40, 180, 271, 349, 431, 570]
    row(
        181,
        xs,
        ["Task", "Pairs", "Route", "Loss, pp", "Cap, pp", "Saved USD / 1,000"],
        True,
    )
    for i, t in enumerate(d.itertuples()):
        focus = t.task_name == "gsm8k"
        row(
            204 + i * 21,
            xs,
            [
                t.task_name,
                t.n,
                "Gemma 9B" if focus else "120B",
                f"{t.loss_pp:.2f}",
                f"{t.upper_pp:.2f}",
                f"{t.saving_k:.5f}",
            ],
            focus=focus,
        )
    body(
        466,
        "The cap is a one-sided 95% paired upper bound. A zero for an unchanged route follows from using the identical observation. Seven proposals lacked validation evidence and four tasks had no cheaper development qualifier. SQuAD uses F1 and stays outside this decision.",
        size=10,
    )
    text(40, 531, "How stable is the decision?", 14, INK, True)
    body(
        552,
        f"Across tasks, the paired 95% bootstrap interval for the accuracy gain is {-p.loss_high:.2f} to {-p.loss_low:.2f} points. Estimated savings range from ${p.saving_low:.5f} to ${p.saving_high:.5f} per 1,000. Removing prompts with any empty response cuts the GSM8K gain to 4.53 points. AIME loses all support under that exclusion.",
    )
    text(40, 633, "What a pilot must establish", 14, BLUE, True)
    body(
        654,
        "Verify queue labels before routing. Run a randomized comparison on representative traffic with blinded grading, actual charges and end-to-end timing. Review regressions by severity, track empty answers and set a latency budget. Retain 120B as the fallback until the quality bound, net benefit and service targets all hold.",
    )
    c.showPage()
    c.save()


if __name__ == "__main__":
    render()
