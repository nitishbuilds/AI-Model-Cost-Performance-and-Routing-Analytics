"""Development nomination followed by one simultaneous confirmation round."""

from pathlib import Path
import json, hashlib
import pandas as pd
from scipy.stats import beta
from .data import prepare, REF, paired_counts
from .source import REV, SOURCES, digest

FILE = Path("policy/v1.json")
SEED = 20260815
MARGIN = 0.02
MIN = 30
BINARY = {
    k: m
    for m, names in {
        "em_mc": "arc_challenge boolq commonsense_qa hellaswag mmlu mmlu_pro openbook_qa",
        "GSM8K": "gsm8k aime_2020_2024",
        "MATH": "math",
        "code_eval": "human_eval mbpp",
    }.items()
    for k in names.split()
}


def upper(n, r, h, family=1):
    # Union bound over both discordance probabilities and all proposed switches.
    if not n:
        return None
    tail = 0.05 / (2 * family)
    hi = 1 if r == n else beta.isf(tail, r + 1, n - r)
    lo = 0 if h == 0 else beta.ppf(tail, h, n - h + 1)
    return float(hi - lo)


def partition(train):
    groups = train[["task_name", "prompt"]].drop_duplicates().copy()
    groups["order"] = groups.prompt.map(
        lambda p: hashlib.sha256(f"{SEED}|{p}".encode()).hexdigest()
    )
    groups = groups.sort_values(["task_name", "order"])
    by = groups.groupby("task_name")
    groups["development"] = by.cumcount() < (0.7 * by.prompt.transform("size")).round()
    return train.merge(groups.drop(columns="order"), validate="many_to_one")


def select(train):
    if set(train["split"]) != {"train"}:
        raise ValueError("Training only")
    if set(zip(train.task_name, train.metric)) != set(BINARY.items()):
        raise ValueError("Task definition changed")
    d = partition(train)
    dev = d[d.development]
    mix = (
        d.drop_duplicates("prompt").task_name.value_counts(normalize=True).sort_index()
    )
    scores = (
        dev.groupby(["task_name", "model_name"])
        .agg(
            n=("prompt", "size"), quality=("performance", "mean"), cost=("usd", "mean")
        )
        .reset_index()
    )
    if not scores.groupby("model_name").size().eq(len(mix)).all():
        raise ValueError("Incomplete development coverage")
    single = scores.assign(w=scores.task_name.map(mix))
    for c in ["quality", "cost"]:
        single[c] *= single.w
    best = (
        single.groupby("model_name")[["quality", "cost"]]
        .sum()
        .reset_index()
        .sort_values(["quality", "cost", "model_name"], ascending=[False, True, True])
        .iloc[0]
        .model_name
    )
    tasks = {}
    for task, t in scores.groupby("task_name"):
        ref = t[t.model_name == REF].iloc[0]
        ok = t[(t.n >= MIN) & (t.quality >= ref.quality - MARGIN) & (t.cost < ref.cost)]
        choice = (
            None
            if ok.empty
            else ok.sort_values(
                ["cost", "quality", "model_name"], ascending=[True, False, True]
            )
            .iloc[0]
            .model_name
        )
        tasks[task] = dict(
            weight=mix[task], proposal=choice, dev_n=int(ref.n), model=REF
        )
    # All nominations and the single-model baseline are fixed before validation.
    family = sum(bool(t["proposal"]) for t in tasks.values())
    for task, t in tasks.items():
        v = d[(~d.development) & (d.task_name == task)]
        n = v.prompt.nunique()
        t.update(
            validation_n=n,
            reason=(
                "No cheaper qualifier"
                if t["dev_n"] >= MIN
                else "Low development support"
            ),
        )
        if not t["proposal"]:
            continue
        v = v[v.model_name == t["proposal"]]
        _, h, r, _ = paired_counts(v.performance, v.baseline)
        bound = upper(n, r, h, family)
        t.update(
            regressions=r,
            recoveries=h,
            upper_pp=100 * bound if n else None,
            saving_k=float(v.saving.mean() * 1000) if n else None,
        )
        if n < MIN:
            t["reason"] = "Low validation support"
        elif t["saving_k"] <= 0:
            t["reason"] = "No validation savings"
        elif bound > MARGIN:
            t["reason"] = "Inconclusive quality"
        else:
            t.update(reason="Confirmed", model=t["proposal"])
    return (
        dict(
            version=1,
            revision=REV,
            inputs={k: SOURCES[k][2] for k in ["train", "prices"]},
            binary=BINARY,
            seed=SEED,
            split="First round(70% of n) per task by SHA256(seed|prompt) for development",
            cohort="Complete 18-model panels. First embedding per content. Exclude conflicts and any test content seen in train.",
            minimum_per_stage=MIN,
            margin_pp=MARGIN * 100,
            proposals=family,
            baseline=best,
            tasks=tasks,
        ),
        scores,
    )


def refit():
    con, *_ = prepare("train")
    policy, scores = select(con.sql("select *, 'train' as split from paired").df())
    scores.to_csv("policy/screen.csv", index=False, float_format="%.12g")
    policy["screen_sha256"] = digest(Path("policy/screen.csv"))
    FILE.write_text(json.dumps(policy, indent=2, sort_keys=True) + "\n")
    FILE.with_suffix(".sha256").write_text(digest(FILE) + "\n")


def load():
    p = json.loads(FILE.read_text())
    if (
        digest(FILE) != FILE.with_suffix(".sha256").read_text().strip()
        or p["revision"] != REV
        or p["inputs"] != {k: SOURCES[k][2] for k in ["train", "prices"]}
        or digest(Path("policy/screen.csv")) != p["screen_sha256"]
    ):
        raise ValueError("Unverified policy")
    return p


if __name__ == "__main__":
    refit()
