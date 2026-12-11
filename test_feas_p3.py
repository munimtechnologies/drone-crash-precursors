"""Tests for feas_p3.py (standard library only). Apache-2.0. MV2 of Munim, Inc."""

import datetime as dt
import gzip
import json
import os
import tempfile
import unittest

import feas_p3 as F


def ts(day):
    return int(dt.datetime.fromisoformat(day + "T12:00:00+00:00").timestamp())


def entry(vid, day, rating, vft, dur=300, hw="PX4_FMU_V6X", start=True):
    return {"log_id": "x", "log_date": day, "vehicle_uuid": vid, "rating": rating, "vehicle_flight_time": vft,
            "duration_s": dur, "sys_hw": hw, "mav_type": "Quadrotor", "error_labels": [],
            "start_time_utc": ts(day) if start else 0}


INDEX = [
    entry("a", "2026-01-01", "good", 100),
    entry("a", "2026-02-01", "great", 200),
    entry("a", "2026-03-01", "good", 300),
    entry("a", "2026-03-01", "good", 300),          # re-upload of the same flight
    entry("a", "2026-03-15", "crash_sw_hw", 400),
    entry("b", "2026-03-20", "crash_pilot", 50, start=False),
    entry("c", "2026-03-20", "crash_sw_hw", 10, hw="PX4_SITL"),   # simulation: excluded
    entry("d", "2026-03-20", "crash_sw_hw", 10, dur=10),          # too short: excluded
    entry("", "2026-03-20", "crash_sw_hw", 10),                   # no vehicle: excluded
]


class T(unittest.TestCase):
    def check(self, res):
        self.assertTrue(res["ok"], res.get("error"))
        self.assertEqual(res["index_entries"], 9)
        self.assertEqual(res["eligible_logs"], 6)
        self.assertEqual(res["vehicles"], 2)
        self.assertEqual(res["start_time_present"], 5)
        self.assertEqual(res["upload_minus_start_days"], {"within_1_day": 5})
        hw = res["groups"]["crash_sw_hw"]
        self.assertEqual(hw["logs"], 1)
        self.assertEqual(hw["up_3_in_90"], 1)        # 3 distinct earlier flights; the re-upload counts once
        self.assertEqual(hw["st_3_in_90"], 1)
        self.assertNotIn("up_5_in_180", hw)
        self.assertNotIn("vehicle_has_later_logs", hw)
        self.assertEqual(hw["st_3_in_90_by_type"], {"Quadrotor": 1})
        cp = res["groups"]["crash_pilot"]
        self.assertEqual(cp["logs"], 1)
        self.assertEqual(cp["up_has_day"], 1)
        self.assertNotIn("st_has_day", cp)           # no start time on that log
        self.assertNotIn("up_3_in_90", cp)
        gg = res["groups"]["good_great"]
        self.assertEqual(gg["logs"], 4)
        self.assertEqual(gg["vehicle_has_later_logs"], 4)
        self.assertNotIn("up_3_in_90", gg)

    def run_on(self, data, gz):
        with tempfile.TemporaryDirectory(prefix="mv2-feas-p3-test-") as d:
            p = os.path.join(d, "dbinfo")
            raw = json.dumps(data).encode("utf-8")
            with open(p, "wb") as f:
                f.write(gzip.compress(raw) if gz else raw)
            out = os.path.join(d, "out")
            rc = F.main(["--index", p, "--out-dir", out])
            with open(os.path.join(out, "feas_p3.json"), encoding="utf-8") as f:
                return rc, json.load(f)

    def test_plain(self):
        rc, res = self.run_on(INDEX, gz=False)
        self.assertEqual(rc, 0)
        self.check(res)

    def test_gzip(self):
        rc, res = self.run_on(INDEX, gz=True)
        self.assertEqual(rc, 0)
        self.check(res)

    def test_failure_still_writes_report(self):
        with tempfile.TemporaryDirectory(prefix="mv2-feas-p3-test-") as d:
            out = os.path.join(d, "out")
            rc = F.main(["--index", os.path.join(d, "missing"), "--out-dir", out])
            self.assertEqual(rc, 1)
            with open(os.path.join(out, "feas_p3.json"), encoding="utf-8") as f:
                res = json.load(f)
            self.assertFalse(res["ok"])
            self.assertIn("error", res)

    def test_control_cap(self):
        rows = [F.slim(entry("z", (dt.date(2025, 1, 1) + dt.timedelta(days=k)).isoformat(), "good", k))
                for k in range(50)]
        res = F.summarise(rows)
        gg = res["groups"]["good_great"]
        self.assertEqual(gg["logs"], 50)
        self.assertEqual(gg["indexed"], F.CONTROL_CAP)
        self.assertEqual(gg["vehicles"], 1)
        self.assertEqual(res["groups"]["crash_sw_hw"]["logs"], 0)

    def test_start_day_bounds(self):
        self.assertIsNone(F.start_day(0))
        self.assertIsNone(F.start_day("nan"))
        self.assertEqual(F.start_day(ts("2026-03-01")), dt.date(2026, 3, 1).toordinal())


if __name__ == "__main__":
    unittest.main()
