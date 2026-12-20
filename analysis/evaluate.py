"""Matched holdout comparisons and sensitivities under a locked policy."""

import numpy as np, pandas as pd
from .data import prepare, save, REF, SMALL, Path, KEY
from .selection import load, upper, SEED

ARMS = ["120B", "20B", "Quality", "Policy"]


def threshold(saving, extra):
    return saving / extra if saving > 0 and extra > 0 else None


def assignments(policy):
    return pd.DataFrame(
        [
            (task, t["weight"], arm, model)
            for task, t in policy["tasks"].items()
            for arm, model in zip(ARMS, [REF, SMALL, policy["baseline"], t["model"]])
        ],
        columns=["task_name", "weight", "arm", "model_name"],
    )


def distribution(g, observed=False):
    # Invert a weighted empirical CDF over requests, never task summaries.
    s = g.sort_values("response_time")
    w = (
        np.ones(len(g)) / len(g)
        if observed
        else (s.weight / s.groupby("task_name").prompt.transform("size")).values
    )
    return s.response_time.values[np.searchsorted(w.cumsum(), [0.5, 0.95])]


def interval(g):
    # Resample paired request differences together within each task.
    rng = np.random.default_rng(SEED)
    draws = np.zeros((4000, 2))
    for task, t in g.groupby("task_name"):
        a = t.sort_values("prompt")[["loss", "saving"]].to_numpy()
        ix = rng.integers(len(a), size=(len(draws), len(a)))
        draws += t.weight.iloc[0] * a[ix].mean(axis=1)
    return (np.quantile(draws, [0.025, 0.975], axis=0) * [100, 1000]).T.flatten()


def summarize(g, mix):
    a = g.groupby("task_name").agg(
        accuracy=("performance", "mean"),
        cost_k=("usd", "mean"),
        saving_k=("saving", "mean"),
        loss_pp=("loss", "mean"),
        gross_k=("loss", lambda x: (x == 1).mean()),
        recovered_k=("loss", lambda x: (x == -1).mean()),
        switched=("model_name", lambda x: (x != REF).mean()),
    )
    if set(a.index) != set(mix):
        raise ValueError("Missing task support")
    a[["cost_k", "saving_k", "gross_k", "recovered_k"]] *= 1000
    a.loss_pp *= 100
    v = a.mul(pd.Series(mix), axis=0).sum().to_dict()
    v.update(
        n=len(g),
        regressions=int((g.loss == 1).sum()),
        recoveries=int((g.loss == -1).sum()),
    )
    return v


def quality_audit(split, c, g, r):
    audit = (
        g.groupby(["task_name", "metric", "disposition"])
        .agg(
            instances=("prompt", "size"),
            distinct_prompts=("prompt", "nunique"),
            all_18=("complete", "sum"),
            missing_ids=("missing_id", "sum"),
            reused_ids=("reused_id", "sum"),
        )
        .reset_index()
    )
    audit["split"] = split
    raw = c.sql(
        """select model_name,count(*) as runs, sum(input_usd) as input_usd,
 sum(output_usd) as output_usd,sum(usd) as full_usd,
 count(*) filter(where output_tokens=0) as zero_output,
 count(*) filter(where length(trim(response))=0) as empty,
 count(*) filter(where output_tokens=0 and performance<>0) as zero_with_credit,
 count(*) filter(where output_tokens>=512) as long_output,
 max(output_tokens) as max_output,
 count(*) filter(where performance=0) as no_credit,
 sum(usd) filter(where performance=0) as no_credit_usd
 from priced group by model_name order by model_name"""
    ).df()
    raw["split"] = split
    save(
        pd.DataFrame(
            [
                dict(
                    split=split,
                    exact_duplicates=r.duplicated().sum(),
                    invalid_telemetry=c.sql(
                        "select sum(invalid) from validation"
                    ).fetchone()[0],
                    **{"null_" + k: v for k, v in r.isna().sum().items()}
                )
            ]
        ),
        split + "_checks",
    )
    return audit, raw


def run():
    p = load()
    audits = []
    costs = []
    for s in ["train", "test"]:
        c, g, r, rates = prepare(s)
        a, b = quality_audit(s, c, g, r)
        audits.append(a)
        costs.append(b)
        save(
            c.sql(
                "select * from leaderboard order by task_name, quality_rank, model_name"
            ).df(),
            s + "_models",
        )
    save(pd.concat(audits), "coverage")
    save(pd.concat(costs), "spend")
    save(rates, "prices")
    mapping = assignments(p)
    c.register("assignments", mapping)
    c.execute(Path("sql/evaluation.sql").read_text())
    panel = c.sql("select * from arms order by arm,task_name,prompt").df()
    if (
        panel.duplicated(["arm", "prompt"]).any()
        or not panel.groupby("prompt").size().eq(4).all()
    ):
        raise ValueError("Unmatched arms")
    base = g[g.metric != "f1_score"].groupby("task_name").prompt.nunique()
    if set(base.index) != set(p["tasks"]):
        raise ValueError("Unsupported test tasks")
    mix = {k: t["weight"] for k, t in p["tasks"].items()}
    rows = c.sql("select * from results order by arm,task_name").df()
    rows["eligible"] = rows.task_name.map(base)
    rows["coverage"] = rows.n / rows.eligible
    rows["observed_share"] = rows.n / rows.groupby("arm").n.transform("sum")
    rows["upper_pp"] = [
        0 if t.model_name == REF else 100 * upper(t.n, t.regressions, t.recoveries)
        for t in rows.itertuples()
    ]
    rows["extra_k"] = rows.loss_pp * 10
    for k in ["both_correct", "both_wrong", "regressions", "recoveries"]:
        rows[k + "_rate"] = rows[k] / rows.n
    rows["break_even"] = [threshold(s, e) for s, e in zip(rows.saving_k, rows.extra_k)]
    rows["downside_k"] = rows.saving_k - 10 * rows.regressions / rows.n
    np.testing.assert_allclose(
        rows.loss_pp * rows.n / 100, rows.regressions - rows.recoveries, atol=1e-10
    )
    assert (
        rows[["both_correct", "both_wrong", "regressions", "recoveries"]].sum(axis=1)
        == rows.n
    ).all()
    save(rows, "pairs")
    dec = rows[rows.arm == "Policy"].copy()
    dec["reason"] = [
        (
            p["tasks"][t.task_name]["reason"]
            if t.model_name == REF
            else (
                "Controlled pilot"
                if t.upper_pp <= 2 and t.saving_k > 0 and t.n >= 30
                else "Hold • unconfirmed"
            )
        )
        for t in dec.itertuples()
    ]
    save(dec, "decisions")
    sql = c.sql("select * from standard").df().fillna(0).set_index("arm")
    stats = []
    sens = []
    detail = []
    # Exclude entire groups, not single failed executions, in stress tests.
    flags = c.sql(
        """select prompt, bool_or(output_tokens=0) as empty_run,
 bool_or(output_tokens>=512) as long_run from matched group by prompt"""
    ).df()
    for arm in ARMS:
        data = panel[panel.arm == arm]
        v = summarize(data, mix)
        for k, x in sql.loc[arm].items():
            np.testing.assert_allclose(v["n" if k == "requests" else k], x, atol=1e-10)
        v["median_s"], v["p95_s"] = distribution(data)
        v["loss_low"], v["loss_high"], v["saving_low"], v["saving_high"] = interval(
            data
        )
        v["extra_k"] = v["loss_pp"] * 10
        v.update(
            arm=arm,
            eligible=int(base.sum()),
            coverage=len(data) / base.sum(),
            break_even=threshold(v["saving_k"], v["extra_k"]),
            net_cent_k=v["saving_k"] - 0.01 * v["extra_k"],
            downside_k=v["saving_k"] - 0.01 * v["gross_k"],
        )
        stats.append(v)
        for label, subset in [
            ("Observed mix", data),
            ("Exclude empty", data[~data.prompt.isin(flags[flags.empty_run].prompt)]),
            ("Exclude long", data[~data.prompt.isin(flags[flags.long_run].prompt)]),
        ]:
            z = dict(
                arm=arm,
                case=label,
                n=len(subset),
                missing=" ".join(sorted(set(mix) - set(subset.task_name))),
            )
            if not z["missing"]:
                z.update(
                    summarize(
                        subset,
                        (
                            subset.task_name.value_counts(normalize=True).to_dict()
                            if label == "Observed mix"
                            else mix
                        ),
                    )
                )
            sens.append(z)
            for task, part in subset.groupby("task_name"):
                detail.append(
                    dict(
                        arm=arm,
                        case=label,
                        task_name=task,
                        n=len(part),
                        loss_pp=100 * part.loss.mean(),
                        saving_k=1000 * part.saving.mean(),
                    )
                )
    save(pd.DataFrame(detail), "sensitivity_tasks")
    save(
        c.sql(
            """select task_name, model_name, count(*) as n,
 count(*) filter(where output_tokens=0) as empty_outputs,
 count(*) filter(where output_tokens>=512) as long_outputs
 from matched group by all order by task_name,model_name"""
        ).df(),
        "telemetry",
    )
    save(pd.DataFrame(stats), "overall")
    save(pd.DataFrame(sens), "sensitivity")


if __name__ == "__main__":
    run()
