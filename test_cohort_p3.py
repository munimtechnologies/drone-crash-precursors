"""Tests for cohort_p3.py on synthetic index rows. Expected values were worked out by hand (see comments)."""

import unittest

import cohort_p3 as co


def mk(v, up, rating="", dur=100.0, errs=0, warns=0, ver="v1", mav="2", hw="HW", lid=None):
    return {"v": v, "up": up, "rating": rating, "mav": mav, "dur": dur, "errs": errs, "warns": warns,
            "ver": ver, "hw": hw, "id": lid if lid is not None else "%s-%d-%s" % (v, up, dur)}


def rows():
    r = []
    # A: flights on days 100, 150, 200, 290 (different durations), crash_sw_hw on day 300 -> case, k = 3
    #    (history nearest first: 290, 200, 150; day 100 is the fourth and is left out).
    r += [mk("A", 100, dur=101.0), mk("A", 150, dur=102.0), mk("A", 200, dur=103.0), mk("A", 290, dur=105.0),
          mk("A", 300, "crash_sw_hw", dur=104.0)]
    # B: crash_pilot on day 50, one earlier flight on day 40 -> pilot, k = 1.
    r += [mk("B", 40, dur=201.0, errs=2, warns=1), mk("B", 50, "crash_pilot", dur=202.0)]
    # C: crash_sw_hw with only same-day flights -> no history -> not in the study.
    r += [mk("C", 20, "crash_sw_hw", dur=301.0), mk("C", 20, dur=302.0)]
    # D: crash_sw_hw on day 10 without history, crash_sw_hw again on day 500 with a flight on day 400 -> case, k = 1,
    #    gap 100 (the first QUALIFYING crash).
    r += [mk("D", 10, "crash_sw_hw", dur=401.0), mk("D", 400, dur=402.0), mk("D", 500, "crash_sw_hw", dur=403.0)]
    # E: both a pilot crash and a hardware crash; the hardware crash (day 60) has history on day 30 -> case.
    r += [mk("E", 30, dur=501.0), mk("E", 40, "crash_pilot", dur=502.0), mk("E", 60, "crash_sw_hw", dur=503.0)]
    # F: three good flights on days 10, 20, 30 -> control; the index flight is day 20 or day 30 (day 10 has no
    #    history), so k is 1 or 2.
    r += [mk("F", 10, "good", dur=601.0), mk("F", 20, "great", dur=602.0), mk("F", 30, "good", dur=603.0)]
    # G: one good flight only -> no history -> out.  H: unrated flights only -> out.
    r += [mk("G", 10, "good", dur=701.0)]
    r += [mk("H", 10, dur=801.0), mk("H", 20, dur=802.0)]
    # I: good flight on day 900 whose only earlier flight is 500 days before -> outside the window -> out.
    r += [mk("I", 400, dur=901.0), mk("I", 900, "good", dur=902.0)]
    # J: crash_pilot on day 10 whose only earlier flight is itself a crash -> no history -> out.
    r += [mk("J", 5, "crash_pilot", dur=1001.0), mk("J", 10, "crash_pilot", dur=1002.0)]
    return r


class TestCohort(unittest.TestCase):
    def setUp(self):
        self.vehicles, self.counts = co.build_cohort(rows())
        self.by_v = {e["v"]: e for e in self.vehicles}

    def test_who_is_in(self):
        self.assertEqual(sorted(self.by_v), ["A", "B", "D", "E", "F"])
        self.assertEqual({v: e["group"] for v, e in self.by_v.items()},
                         {"A": "case", "B": "pilot", "D": "case", "E": "case", "F": "control"})

    def test_history_nearest_first_and_capped(self):
        a = self.by_v["A"]
        self.assertEqual(a["k"], 3)
        self.assertEqual([h["gap_d"] for h in a["history"]], [10, 100, 150])

    def test_first_qualifying_crash(self):
        d = self.by_v["D"]
        self.assertEqual((d["k"], d["history"][0]["gap_d"]), (1, 100))

    def test_crash_flights_are_never_history(self):
        e = self.by_v["E"]
        self.assertEqual([h["gap_d"] for h in e["history"]], [30])

    def test_control_index_has_history(self):
        f = self.by_v["F"]
        self.assertIn(f["k"], (1, 2))
        self.assertTrue(all(h["gap_d"] > 0 for h in f["history"]))

    def test_msg_per_min(self):
        b_ = self.by_v["B"]
        # 3 messages in 201 s -> 3 / 3.35 min = 0.8955
        self.assertAlmostEqual(b_["history"][0]["msg_per_min"], 0.8955, places=4)
        self.assertIsNone(co.msg_per_min({"dur": 10.0, "errs": 1, "warns": 1}))
        self.assertIsNone(co.msg_per_min({"dur": None, "errs": 1, "warns": 1}))
        self.assertIsNone(co.msg_per_min({"dur": 100.0, "errs": None, "warns": 1}))

    def test_counts(self):
        g = self.counts["groups"]
        self.assertEqual((g["case"]["vehicles"], g["pilot"]["vehicles"], g["control"]["vehicles"]), (3, 1, 1))
        self.assertEqual(g["case"]["history_logs"], 5)
        self.assertEqual(g["case"]["by_history_logs"], {"1": 2, "3": 1})
        self.assertEqual(self.counts["eligible_control_vehicles"], 1)

    def test_order_is_label_blind_and_stable(self):
        again, _ = co.build_cohort(list(reversed(rows())))
        self.assertEqual([e["v"] for e in again], [e["v"] for e in self.vehicles])
        self.assertEqual([e["v"] for e in self.vehicles], sorted(self.by_v, key=co.sha))

    def test_control_cap(self):
        r = []
        for n in range(6):
            v = "K%d" % n
            r += [mk(v, 10, dur=10.0 + n), mk(v, 20, "good", dur=50.0 + n)]
        vehicles, counts = co.build_cohort(r, max_controls=4)
        self.assertEqual(len(vehicles), 4)
        self.assertEqual(counts["eligible_control_vehicles"], 6)
        self.assertEqual([e["v"] for e in vehicles], sorted(["K%d" % n for n in range(6)], key=co.sha)[:4])

    def test_reupload_collapsed(self):
        # The same flight uploaded twice (same fingerprint), second copy rated crash_sw_hw on day 20: one flight,
        # kept on day 10, rated crash; the flight on day 5 is its history.
        r = [mk("R", 5, dur=11.0), mk("R", 10, dur=12.0, lid="first"), mk("R", 20, "crash_sw_hw", dur=12.0, lid="second")]
        vehicles, _ = co.build_cohort(r)
        self.assertEqual(len(vehicles), 1)
        self.assertEqual((vehicles[0]["group"], vehicles[0]["history"][0]["gap_d"]), ("case", 5))

    def test_slim3_keeps_log_id(self):
        e = {"vehicle_uuid": "u1", "sys_hw": "PX4_FMU_V5", "duration_s": 120, "log_date": "2025-03-04 10:00:00",
             "rating": "good", "mav_type": "Quadrotor", "num_logged_errors": 1, "num_logged_warnings": 2,
             "ver_sw": "abc", "log_id": "xyz"}
        s = co.slim3(e)
        self.assertEqual((s["id"], s["v"], s["rating"], s["errs"], s["warns"]), ("xyz", "u1", "good", 1.0, 2.0))
        self.assertIsNone(co.slim3(dict(e, sys_hw="SITL")))


if __name__ == "__main__":
    unittest.main()
