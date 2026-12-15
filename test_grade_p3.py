"""Tests for grade_p3.py on synthetic rows. Expected values were worked out by hand (see comments)."""

import json
import os
import tempfile
import unittest

import grade_p3 as g


def row(vh, group, vib=None, clip=None, sat=None, msg=None, ok=True, mav="Quadrotor", gap=5):
    return {"vh": vh, "group": group, "mav": mav, "gap_d": gap, "health_ok": ok, "vib_median": vib,
            "clip_per_min": clip, "sat_share": sat, "msg_per_min": msg}


class TestPieces(unittest.TestCase):
    def test_median(self):
        self.assertEqual(g.median([3, 1, 2]), 2)
        self.assertEqual(g.median([4, 1, 2, 3]), 2.5)
        self.assertIsNone(g.median([]))

    def test_midranks(self):
        # 1: (0 + 0.5) / 4; the two 2s: (1 + 1) / 4; 3: (3 + 0.5) / 4
        self.assertEqual(g.midranks([1, 2, 2, 3]), [0.125, 0.5, 0.5, 0.875])

    def test_auc(self):
        self.assertEqual(g.auc([3, 4], [1, 2]), 1.0)
        self.assertEqual(g.auc([1], [1]), 0.5)
        self.assertAlmostEqual(g.auc([2], [1, 2, 3]), 0.5)      # (1 below + half of 1 tie) / 3
        self.assertIsNone(g.auc([], [1]))

    def test_wilson(self):
        lo, hi = g.wilson(0, 10)
        self.assertAlmostEqual(lo, 0.0, places=4)
        self.assertAlmostEqual(hi, 0.2775, places=3)
        lo, hi = g.wilson(5, 10)
        self.assertAlmostEqual(lo, 0.2366, places=3)
        self.assertAlmostEqual(hi, 0.7634, places=3)
        self.assertIsNone(g.wilson(0, 0))

    def test_pctl(self):
        self.assertEqual(g.pctl(list(range(1, 11))), 9)           # position ceil(9) = 9 of 10
        self.assertEqual(g.pctl(list(range(1, 21))), 18)
        self.assertEqual(g.pctl(list(range(1, 111))), 99)         # 0.9 * 110 must not round up to 100
        self.assertEqual(g.pctl([5]), 5)

    def test_vehicle_values(self):
        rows = [row("a", "case", vib=2.0, gap=9), row("a", "case", vib=4.0, gap=3),
                row("a", "case", vib=100.0, ok=False), row("b", "control", vib=None, msg=1.5)]
        v = {x["vh"]: x for x in g.vehicle_values(rows)}
        self.assertEqual((v["a"]["logs"], v["a"]["measured"], v["a"]["ind"], v["a"]["nearest_gap_d"]),
                         (3, 2, {"vib": 3.0}, 3))
        self.assertEqual(v["b"]["ind"], {"msg": 1.5})

    def test_scores(self):
        veh = [{"vh": "w", "ind": {"vib": 1.0, "clip": 0.0}}, {"vh": "x", "ind": {"vib": 2.0, "clip": 0.0}},
               {"vh": "y", "ind": {"vib": 3.0, "clip": 5.0}}, {"vh": "z", "ind": {"vib": 4.0, "clip": 0.0}},
               {"vh": "none", "ind": {}}]
        s = g.scores(veh, "max")
        # vib ranks .125 .375 .625 .875; clip ranks: the three zeros (0 + 1.5) / 4 = .375, the 5: 3.5 / 4 = .875
        self.assertAlmostEqual(s["z"], 0.875 ** 2)
        self.assertAlmostEqual(s["y"], 0.875 ** 2)
        self.assertAlmostEqual(s["w"], 0.375 ** 2)
        self.assertNotIn("none", s)
        m = g.scores(veh, "mean")
        self.assertAlmostEqual(m["z"], (0.875 + 0.375) / 2)
        one = g.scores([{"vh": "p", "ind": {"vib": 1.0}}, {"vh": "q", "ind": {"vib": 2.0}}], "max")
        self.assertAlmostEqual(one["q"], 0.75)                    # one indicator: the percentile itself

    def test_perm_test(self):
        items = [("case", "Q", 100.0 + i) for i in range(5)] + [("control", "Q", float(i)) for i in range(15)]
        p, used = g.perm_test(items, "case", n_perm=2000)
        self.assertLess(p, 0.01)
        self.assertEqual(used, 1)
        same = [("case", "Q", 1.0)] * 5 + [("control", "Q", 1.0)] * 15
        self.assertEqual(g.perm_test(same, "case", n_perm=200)[0], 1.0)
        self.assertEqual(g.perm_test([("case", "Q", 1.0), ("case", "Q", 2.0)], "case", n_perm=10), (None, 0))
        # Two strata; only the first holds both labels, and there the case is the higher of two: p is about 1/2.
        mixed = [("case", "A", 5.0), ("control", "A", 1.0), ("control", "B", 9.0), ("control", "B", 8.0)]
        p, used = g.perm_test(mixed, "case", n_perm=2000)
        self.assertEqual(used, 1)
        self.assertTrue(0.4 < p < 0.6)
        self.assertEqual(g.perm_test(items, "case", n_perm=300), g.perm_test(items, "case", n_perm=300))


class TestGrade(unittest.TestCase):
    def test_held(self):
        rows = [row("c%02d" % i, "case", vib=10.0 + i) for i in range(40)]
        rows += [row("k%02d" % i, "control", vib=1 + 0.01 * i) for i in range(80)]
        rows += [row("p%02d" % i, "pilot", vib=0.5) for i in range(12)]
        r = g.grade(rows, n_perm=400)
        self.assertEqual(r["P1"]["verdict"], "held")
        self.assertEqual(r["P1"]["auc"], 1.0)
        self.assertEqual((r["P1"]["n_case"], r["P1"]["n_control"]), (40, 80))
        self.assertEqual(r["P2"]["verdict"], "held")
        d = r["D1"]["vib"]
        self.assertEqual(d["above"]["case"]["share"], 1.0)
        self.assertEqual(d["above"]["control"]["k"], 8)           # by construction 10% of controls are above p90
        self.assertEqual(d["above"]["pilot"]["k"], 0)
        self.assertEqual(r["vehicles"]["case"]["measured"], 40)
        self.assertEqual(r["D1"]["sat"]["n"], {"case": 0, "control": 0, "pilot": 0})

    def test_null_fails(self):
        rows = [row("c%02d" % i, "case", vib=0.5 + 2 * i) for i in range(40)]     # spread evenly among controls
        rows += [row("k%02d" % i, "control", vib=float(i)) for i in range(80)]
        r = g.grade(rows, n_perm=400)
        self.assertEqual(r["P1"]["verdict"], "failed")
        self.assertAlmostEqual(r["P1"]["auc"], 0.5, places=4)
        self.assertGreater(r["P1"]["p"], 0.2)
        self.assertEqual(r["P2"]["verdict"], "too few")

    def test_too_few(self):
        rows = [row("c%d" % i, "case", vib=9.0) for i in range(5)]
        rows += [row("k%02d" % i, "control", vib=1.0) for i in range(80)]
        r = g.grade(rows, n_perm=50)
        self.assertEqual(r["P1"]["verdict"], "too few")
        self.assertIsNone(r["P1"]["auc"])

    def test_unmeasured_vehicles_do_not_count(self):
        rows = [row("c%02d" % i, "case", vib=9.0, ok=(i < 10)) for i in range(40)]
        rows += [row("k%02d" % i, "control", vib=1.0) for i in range(80)]
        r = g.grade(rows, n_perm=50)
        self.assertEqual((r["vehicles"]["case"]["in_rows"], r["vehicles"]["case"]["measured"]), (40, 10))
        self.assertEqual(r["P1"]["verdict"], "too few")

    def test_main_writes_files(self):
        rows = [row("c%02d" % i, "case", vib=10.0 + i, clip=0.0) for i in range(3)]
        rows += [row("k%02d" % i, "control", vib=1.0 + i, clip=0.0) for i in range(3)]
        with tempfile.TemporaryDirectory(prefix="mv2-grade-p3-test-") as d:
            p = os.path.join(d, "rows.jsonl")
            with open(p, "w", encoding="utf-8") as f:
                for x in rows:
                    f.write(json.dumps(x) + "\n")
            self.assertEqual(g.main(["--rows", p, "--out-dir", d]), 0)
            with open(os.path.join(d, "grade_p3.json"), encoding="utf-8") as f:
                res = json.load(f)
            with open(os.path.join(d, "vehicles_p3.jsonl"), encoding="utf-8") as f:
                table = [json.loads(x) for x in f if x.strip()]
        self.assertEqual(res["P1"]["verdict"], "too few")
        self.assertEqual(len(table), 6)
        self.assertEqual(set(table[0]), {"vh", "group", "mav", "measured", "nearest_gap_d", "ind", "score"})


if __name__ == "__main__":
    unittest.main()
