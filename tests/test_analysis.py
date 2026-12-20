"""Offline invariants. Small fixtures never enter the publication pipeline."""

import unittest, tempfile, json
from pathlib import Path
import duckdb, pandas as pd, numpy as np
from analysis import data, selection, evaluate, build
from analysis.data import REF, SMALL


class Analysis(unittest.TestCase):
    def test_key_audit(self):
        frame = pd.DataFrame(
            [
                ["a", i, m, "x", None, "1", "em_mc", None]
                for i in range(2)
                for m in [REF, SMALL]
            ],
            columns=data.KEY + ["model_name"] + data.META,
        )
        g = data.audit(frame, set())
        self.assertEqual(g.disposition.tolist(), ["retain", "repeat"])
        self.assertTrue(
            (data.audit(frame, set(g.prompt)).disposition == "overlap").all()
        )
        with self.assertRaises(ValueError):
            data.audit(pd.concat([frame, frame]), set())
        frame.loc[0, "ground_truth"] = "2"
        with self.assertRaises(ValueError):
            data.audit(frame, set())
        frame.loc[1, "ground_truth"] = "2"
        self.assertTrue((data.audit(frame, set()).disposition == "conflict").all())
        self.assertNotEqual(data.fingerprint("x ", None), data.fingerprint("x", None))

    def test_price_join(self):
        p = pd.read_csv("results/prices.csv")
        data.check_prices(p)
        with self.assertRaises(ValueError):
            data.check_prices(pd.concat([p.iloc[:-1], p.iloc[[0]]]))
        p.loc[0, "input_price_per_1m"] = np.inf
        with self.assertRaises(ValueError):
            data.check_prices(p)

    def test_sql(self):
        con = duckdb.connect()
        prices = pd.read_csv("results/prices.csv")
        con.register("prices", prices)
        con.execute(
            """create table executions as select model_name, 't' as task_name,1 as embedding_id,
   'x' as prompt, 'retain' as disposition, 'em_mc' as metric, 0 as performance,1.0 as response_time,
   100 as input_tokens,0 as output_tokens, 100 as token_num from prices"""
        )
        con.execute(Path("sql/observations.sql").read_text())
        self.assertEqual(con.sql("select count(*) from matched").fetchone()[0], 18)
        self.assertIsNone(
            con.sql("select max(per_correct) from leaderboard").fetchone()[0]
        )
        self.assertAlmostEqual(
            con.sql(
                "select usd from matched where model_name='gpt-oss-20b'"
            ).fetchone()[0],
            0.000005,
        )
        con.execute(
            "update executions set input_tokens=null where model_name='gpt-oss-20b'"
        )
        self.assertEqual(con.sql("select count(*) from matched").fetchone()[0], 0)

    def test_no_leakage(self):
        rows = [
            (
                task,
                str(i) + task,
                metric,
                m,
                int(i % 2 == 0),
                int(i % 2 == 0),
                usd,
                1 - usd,
                "train",
            )
            for task, metric in selection.BINARY.items()
            for i in range(100)
            for m, usd in [(REF, 1), (SMALL, 0.2)]
        ]
        train = pd.DataFrame(
            rows,
            columns="task_name prompt metric model_name performance baseline usd saving split".split(),
        )
        holdout = train.assign(split="test")
        both = pd.concat([train, holdout])

        def fit(x):
            return selection.select(x[x.split == "train"])[0]

        first = fit(both)
        both.loc[both.split == "test", "performance"] = 1
        self.assertEqual(first, fit(both))
        with self.assertRaises(ValueError):
            selection.select(both)
        self.assertTrue(all(t["model"] == REF for t in first["tasks"].values()))
        self.assertEqual(first["baseline"], SMALL)
        self.assertEqual(
            selection.partition(train).groupby("prompt").development.nunique().max(), 1
        )

    def test_economics(self):
        for v in [(1, 0), (-1, 2), (0, 0), (1, -2)]:
            self.assertIsNone(evaluate.threshold(*v))
        self.assertEqual(evaluate.threshold(0.1, 5), 0.02)
        self.assertGreater(selection.upper(20, 0, 0), 0.02)
        self.assertGreater(selection.upper(100, 1, 1, 8), selection.upper(100, 1, 1))
        self.assertIsNone(selection.upper(0, 0, 0))

    def test_public_results(self):
        p = selection.load()
        self.assertEqual(sum(t["model"] != REF for t in p["tasks"].values()), 1)
        pairs = pd.read_csv("results/pairs.csv")
        self.assertTrue(pairs.groupby("task_name").n.nunique().eq(1).all())
        self.assertTrue((pairs.n == pairs.eligible).all())
        self.assertTrue(
            (
                pairs.n
                == pairs[
                    ["both_correct", "both_wrong", "regressions", "recoveries"]
                ].sum(axis=1)
            ).all()
        )
        np.testing.assert_allclose(
            pairs.loss_pp, 100 * (pairs.regressions - pairs.recoveries) / pairs.n
        )
        self.assertEqual(len(pairs), 48)
        for arm, t in pairs.groupby("arm"):
            r = pd.read_csv("results/overall.csv").set_index("arm").loc[arm]
            for k in ["accuracy", "cost_k", "saving_k", "loss_pp", "extra_k"]:
                self.assertAlmostEqual((t.weight * t[k]).sum(), r[k])
            self.assertAlmostEqual(r.gross_k - r.recovered_k, r.extra_k)
        models = pd.read_csv("results/test_models.csv")
        self.assertEqual(len(models), 234)
        self.assertTrue(models[models.metric == "f1_score"].per_correct.isna().all())
        np.testing.assert_allclose(models.cost_k, models.input_k + models.output_k)

    def test_captures(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            self.assertFalse(build.images(root))
            folder = root / "assets/powerbi"
            folder.mkdir(parents=True)
            for k in build.CAPTURES:
                f = folder / (k + ".png")
                f.write_bytes(b"fixture")
            snapshot = build.images(root)
            build.protect(snapshot, root)
            f.write_bytes(b"changed")
            with self.assertRaises(ValueError):
                build.protect(snapshot, root)
            (folder / "other.svg").touch()
            with self.assertRaises(ValueError):
                build.images(root)
