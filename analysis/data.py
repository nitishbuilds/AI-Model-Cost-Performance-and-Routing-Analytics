"""Audit identity independently of model outcomes. Only summaries leave memory."""

import hashlib, json
from pathlib import Path
import duckdb, numpy as np, pandas as pd
from .source import preflight

KEY = ["task_name", "embedding_id"]
META = ["query", "choices", "ground_truth", "metric", "task_id"]
REF = "gpt-oss-120b"
SMALL = "gpt-oss-20b"
OUT = Path("results")


def save(df, name):
    df.to_csv(OUT / (name + ".csv"), index=False, float_format="%.12g")


def fingerprint(q, c):
    # Preserve whitespace, options, case and order, including an explicit null.
    return hashlib.sha256(json.dumps([q, c], ensure_ascii=False).encode()).hexdigest()


def audit(df, seen):
    if df[KEY + ["model_name", "query", "ground_truth", "metric"]].isna().any().any():
        raise ValueError("Missing identity")
    if df.duplicated(KEY + ["model_name"]).any():
        raise ValueError("Duplicate execution key")
    if (df.groupby(KEY)[META].nunique(dropna=False) > 1).any().any():
        raise ValueError("Inconsistent query or grading context")
    g = df.drop_duplicates(KEY).sort_values(KEY).copy()
    g["prompt"] = [fingerprint(q, c) for q, c in zip(g["query"], g.choices)]
    g["disposition"] = "retain"
    g.loc[g.duplicated("prompt"), "disposition"] = "repeat"
    for col in ["task_name", "metric", "ground_truth"]:
        g.loc[g.groupby("prompt")[col].transform("nunique") > 1, "disposition"] = (
            "conflict"
        )
    g.loc[g.prompt.isin(seen), "disposition"] = "overlap"
    g["missing_id"] = g.task_id.isna()
    g["reused_id"] = ~g.missing_id & g.duplicated(["task_name", "task_id"], keep=False)
    g["complete"] = (
        df.groupby(KEY).size().reindex(pd.MultiIndex.from_frame(g[KEY])).values == 18
    )
    return g


def check_prices(p):
    rates = p[["input_price_per_1m", "output_price_per_1m"]].to_numpy()
    if (
        len(p) != 18
        or not p.model_name.is_unique
        or p.isna().any().any()
        or not np.isfinite(rates).all()
        or (rates < 0).any()
    ):
        raise ValueError("Invalid price card")


def prepare(split):
    paths = preflight()
    prices = pd.read_parquet(paths["prices"]).drop(columns="description")
    check_prices(prices)
    seen = set()
    for s in (["train"] if split == "train" else ["train", "test"]):
        keys = pd.read_parquet(paths[s], columns=KEY + META + ["model_name"])
        g = audit(keys, seen)
        seen.update(g.prompt)
    raw = pd.read_parquet(paths[split])
    if set(raw.model_name) != set(prices.model_name):
        raise ValueError("Model mismatch")
    executions = raw.merge(
        g[KEY + ["prompt", "disposition"]], on=KEY, validate="many_to_one"
    )
    con = duckdb.connect(config={"threads": 1})
    con.register("executions", executions)
    con.register("prices", prices)
    con.execute(Path("sql/observations.sql").read_text())
    if con.sql("select sum(invalid) from validation").fetchone()[0]:
        raise ValueError("Incomplete telemetry requires review")
    # Cross-check independent rate multiplication before any model selection.
    z = raw.merge(prices, on="model_name", validate="many_to_one")
    totals = [
        (z[c + "_tokens"] * z[c + "_price_per_1m"]).sum() / 1e6
        for c in ["input", "output"]
    ]
    sums = con.sql(
        "select sum(input_usd),sum(output_usd),sum(usd) from priced"
    ).fetchone()
    np.testing.assert_allclose(sums, totals + [sum(totals)], rtol=1e-10)
    return con, g, raw, prices


def paired_counts(a, b):
    return [
        int(((a == x) & (b == y)).sum()) for x, y in [(1, 1), (1, 0), (0, 1), (0, 0)]
    ]
