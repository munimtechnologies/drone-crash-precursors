"""Tests for run_p3.py without network, numpy or pyulog: the index reader, the read loop with stand-in fetch and
measure functions, and the cohort-only path of main()."""

import gzip
import json
import os
import tempfile
import unittest

import cohort_p3 as co
import run_p3 as rp


def raw(vid, date, rating="", dur=100, lid="x", hw="PX4_FMU_V5"):
    return {"vehicle_uuid": vid, "sys_hw": hw, "duration_s": dur, "log_date": date + " 10:00:00", "rating": rating,
            "mav_type": "Quadrotor", "num_logged_errors": 0, "num_logged_warnings": 3, "ver_sw": "abc",
            "log_id": lid}


INDEX = [raw("u1", "2025-01-01", lid="u1a"), raw("u1", "2025-02-01", "crash_sw_hw", dur=120, lid="u1b"),
         raw("u2", "2025-01-01", dur=90, lid="u2a"), raw("u2", "2025-01-10", "good", dur=95, lid="u2b"),
         raw("u3", "2025-01-01", lid="u3a", hw="SITL"), raw("", "2025-01-01", lid="none")]

VEHICLES = [
    {"v": "RAWVEH1", "vh": "aaaaaaaaaaaa", "group": "case", "mav": "Quadrotor", "k": 2,
     "history": [{"id": "L1", "gap_d": 3, "msg_per_min": 0.5}, {"id": "L2", "gap_d": 9, "msg_per_min": None}]},
    {"v": "RAWVEH2", "vh": "bbbbbbbbbbbb", "group": "control", "mav": "Quadrotor", "k": 1,
     "history": [{"id": "L3", "gap_d": 1, "msg_per_min": 2.0}]},
]


def fake_fetch(log_id, read_bytes):
    return {"L1": ("ok", b"A" * 10), "L2": ("http 404", None), "L3": ("ok", b"B" * 50)}[log_id]


def fake_measure(data):
    if data[:1] == b"A":
        return {"health_ok": True, "health_reason": "ok", "flight_s": 100.0, "vib_median": 2.5, "clip_per_min": 0.0}
    return {"health_ok": False, "health_reason": "under 60 s in the air", "flight_s": 5.0}


def quiet(*a, **k):
    return None


class TestIndex(unittest.TestCase):
    def check(self, rows, total):
        self.assertEqual(total, 6)
        self.assertEqual(sorted(r["id"] for r in rows), ["u1a", "u1b", "u2a", "u2b"])    # SITL and no-id dropped

    def test_plain_and_gzip(self):
        with tempfile.TemporaryDirectory(prefix="mv2-run-p3-test-") as d:
            p = os.path.join(d, "index.json")
            with open(p, "w", encoding="utf-8") as f:
                json.dump(INDEX, f)
            self.check(*rp.load_index(p))
            pz = os.path.join(d, "index.json.gz")
            with gzip.open(pz, "wb") as f:
                f.write(json.dumps(INDEX).encode("utf-8"))
            self.check(*rp.load_index(pz))


class TestLoop(unittest.TestCase):
    def run_it(self, d, **kw):
        sleeps = []
        args = {"fetch": fake_fetch, "measure_fn": fake_measure, "read_bytes": 50, "sleep": sleeps.append,
                "say": quiet}
        args.update(kw)
        path = os.path.join(d, "rows.jsonl")
        rows, stopped = rp.run_logs(VEHICLES, path, **args)
        with open(path, encoding="utf-8") as f:
            text = f.read()
        return rows, stopped, sleeps, text

    def test_rows(self):
        with tempfile.TemporaryDirectory(prefix="mv2-run-p3-test-") as d:
            rows, stopped, sleeps, text = self.run_it(d)
        self.assertIsNone(stopped)
        self.assertEqual(len(rows), 3)
        self.assertEqual(sleeps, [6.0, 6.0])                      # one pause between requests, none before the first
        self.assertEqual([r["status"] for r in rows], ["ok", "http 404", "ok"])
        self.assertEqual([r["health_ok"] for r in rows], [True, False, False])
        self.assertEqual((rows[0]["vib_median"], rows[0]["clip_per_min"], rows[0]["sat_share"]), (2.5, 0.0, None))
        self.assertEqual((rows[0]["msg_per_min"], rows[0]["j"], rows[1]["j"], rows[1]["bytes"]), (0.5, 0, 1, None))
        self.assertEqual((rows[0]["truncated"], rows[2]["truncated"]), (False, True))
        self.assertEqual(rows[0]["lh"], co.sha("log|L1")[:12])
        self.assertEqual(len(text.strip().split("\n")), 3)
        self.assertNotIn("RAWVEH", text)                          # no vehicle id and no log id in the output
        self.assertNotIn('"id"', text)
        self.assertEqual(json.loads(text.split("\n")[0]), rows[0])

    def test_counts(self):
        with tempfile.TemporaryDirectory(prefix="mv2-run-p3-test-") as d:
            rows = self.run_it(d)[0]
        c = rp.read_counts(rows)
        self.assertEqual(c["case"], {"logs_attempted": 2, "logs_read": 1, "logs_measured": 1,
                                     "vehicles_attempted": 1, "vehicles_measured": 1})
        self.assertEqual(c["control"], {"logs_attempted": 1, "logs_read": 1, "logs_measured": 0,
                                        "vehicles_attempted": 1, "vehicles_measured": 0})
        self.assertEqual(c["pilot"]["logs_attempted"], 0)

    def test_blocked_stops(self):
        def fetch(log_id, read_bytes):
            if log_id == "L2":
                raise rp.Blocked("HTTP 429")
            return fake_fetch(log_id, read_bytes)
        with tempfile.TemporaryDirectory(prefix="mv2-run-p3-test-") as d:
            rows, stopped, _, _ = self.run_it(d, fetch=fetch)
        self.assertEqual((len(rows), stopped), (1, "blocked: HTTP 429"))

    def test_budget_stops(self):
        ticks = iter([0.0, 0.0, 1e9, 1e9, 1e9])
        with tempfile.TemporaryDirectory(prefix="mv2-run-p3-test-") as d:
            rows, stopped, _, _ = self.run_it(d, clock=lambda: next(ticks), budget_min=1.0)
        self.assertEqual((len(rows), stopped), (1, "budget"))

    def test_unreadable_log_is_a_row_not_a_crash(self):
        def measure(data):
            raise ValueError("bad log")
        with tempfile.TemporaryDirectory(prefix="mv2-run-p3-test-") as d:
            rows, stopped, _, _ = self.run_it(d, measure_fn=measure)
        self.assertIsNone(stopped)
        self.assertEqual([r["status"] for r in rows], ["parse error: ValueError", "http 404",
                                                       "parse error: ValueError"])
        self.assertFalse(any(r["health_ok"] for r in rows))


class TestMain(unittest.TestCase):
    def test_cohort_only(self):
        with tempfile.TemporaryDirectory(prefix="mv2-run-p3-test-") as d:
            p = os.path.join(d, "index.json")
            with open(p, "w", encoding="utf-8") as f:
                json.dump(INDEX, f)
            out = os.path.join(d, "out")
            self.assertEqual(rp.main(["--index", p, "--out-dir", out, "--cohort-only"]), 0)
            with open(os.path.join(out, "cohort_counts_p3.json"), encoding="utf-8") as f:
                counts = json.load(f)
            with open(os.path.join(out, "summary_p3.json"), encoding="utf-8") as f:
                summary = json.load(f)
            self.assertFalse(os.path.exists(os.path.join(out, "rows_p3.jsonl")))
        self.assertEqual(counts["index_entries"], 6)
        self.assertEqual((counts["groups"]["case"]["vehicles"], counts["groups"]["control"]["vehicles"],
                          counts["groups"]["pilot"]["vehicles"]), (1, 1, 0))
        self.assertEqual((summary["ok"], summary["stopped"], summary["logs_planned"]), (True, "cohort-only", 2))
        self.assertNotIn("u1", json.dumps(counts))                # counts only: no vehicle or log ids


if __name__ == "__main__":
    unittest.main()
