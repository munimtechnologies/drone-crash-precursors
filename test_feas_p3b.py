"""Tests for feas_p3b.py on synthetic data. Expected numbers were worked out by hand (see comments)."""

import gzip
import io
import json
import os
import tempfile
import unittest

import feas_p3b as b


def mk(v, up, rating="", dur=100.0, errs=0, warns=0, ver="v1", mav="2", hw="HW"):
    return {"v": v, "up": up, "rating": rating, "mav": mav, "dur": dur, "errs": errs, "warns": warns,
            "ver": ver, "hw": hw}


def rows():
    r = []
    # Vehicle A: three unrated flights (days 100, 150, 200; different durations), crash_sw_hw on day 300.
    r += [mk("A", 100, dur=101.0), mk("A", 150, dur=102.0), mk("A", 200, dur=103.0),
          mk("A", 300, "crash_sw_hw", dur=104.0)]
    # Vehicle B: crash_pilot on day 50, one earlier flight on day 40.
    r += [mk("B", 40, dur=201.0), mk("B", 50, "crash_pilot", dur=202.0)]
    # Vehicle C: one flight uploaded twice (same fingerprint): day 10 unrated, day 20 rated crash_sw_hw.
    r += [mk("C", 10, dur=301.0), mk("C", 20, "crash_sw_hw", dur=301.0)]
    # Vehicle D: crash_sw_hw on day 100; two unrated flights the same day (100), one on day 95.
    r += [mk("D", 100, "crash_sw_hw", dur=401.0), mk("D", 100, dur=402.0), mk("D", 100, dur=403.0),
          mk("D", 95, dur=404.0)]
    # Vehicle F: three good flights on days 10, 20, 30.
    r += [mk("F", 10, "good", dur=501.0), mk("F", 20, "great", dur=502.0), mk("F", 30, "good", dur=503.0)]
    return r


class TestPure(unittest.TestCase):
    def test_dedupe_and_rating(self):
        g, removed = b.dedupe([mk("C", 10, dur=301.0), mk("C", 20, "crash_sw_hw", dur=301.0)])
        self.assertEqual(removed, 1)
        self.assertEqual(len(g), 1)
        self.assertEqual(g[0]["up"], 10)                  # earliest upload day kept
        self.assertEqual(g[0]["rating"], "crash_sw_hw")   # the crash rating of the copy survives

    def test_no_duration_never_collapsed(self):
        g, removed = b.dedupe([mk("X", 1, dur=None), mk("X", 2, dur=None)])
        self.assertEqual((len(g), removed), (2, 0))

    def test_history_gaps(self):
        g, _ = b.dedupe([mk("D", 100, "crash_sw_hw", dur=401.0), mk("D", 100, dur=402.0),
                         mk("D", 100, dur=403.0), mk("D", 95, dur=404.0)])
        i = [k for k, x in enumerate(g) if x["rating"] == "crash_sw_hw"][0]
        gaps, same = b.history_gaps(g, i)
        self.assertEqual(gaps, [5])
        self.assertEqual(same, 2)

    def test_crash_flights_are_not_history(self):
        g = [mk("Y", 1, "crash_pilot", dur=1.0), mk("Y", 9, "crash_sw_hw", dur=2.0)]
        gaps, same = b.history_gaps(g, 1)
        self.assertEqual((gaps, same), ([], 0))

    def test_cap_indices(self):
        c = b.cap_indices(list(range(30)), 20)
        self.assertEqual(len(c), 20)
        self.assertEqual((c[0], c[-1]), (0, 29))
        self.assertEqual(c, sorted(set(c)))
        self.assertEqual(b.cap_indices([4, 5], 20), [4, 5])

    def test_rule_key_and_bins(self):
        self.assertEqual(b.rule_key(3, 90), "ge3_within_90d")
        self.assertEqual(b.rule_key(1, 36500), "ge1_within_any")
        self.assertEqual([b.size_bin(n) for n in (1, 2, 3, 4, 9, 10, 29, 30, 500)],
                         ["1", "2-3", "2-3", "4-9", "4-9", "10-29", "10-29", "30+", "30+"])


class TestSummary(unittest.TestCase):
    def test_counts(self):
        s = b.summarise2(rows())
        self.assertEqual(s["eligible_entries"], 15)
        self.assertEqual(s["vehicles"], 5)
        self.assertEqual(s["reupload_entries_collapsed"], 1)
        c = s["groups"]["crash_sw_hw"]
        # A, C and D each give one crash_sw_hw flight; C has no other flight at all.
        self.assertEqual((c["logs_rated_raw"], c["flights"], c["vehicles"], c["indexed"]), (3, 3, 3, 3))
        r = c["rules"]
        # A: gaps 200,150,100. C: none. D: gap 5.
        self.assertEqual(r["ge1_within_365d"], 2)    # A, D
        self.assertEqual(r["ge2_within_365d"], 1)    # A
        self.assertEqual(r["ge3_within_365d"], 1)    # A
        self.assertEqual(r["ge1_within_730d"], 2)
        self.assertEqual(r["ge3_within_90d"], 0)
        self.assertEqual(r["ge5_within_180d"], 0)
        self.assertEqual(r["ge1_within_any"], 2)
        self.assertEqual(r["ge3_within_any"], 1)
        self.assertEqual(c["vehicles_with_rule"]["ge1_within_365d"], 2)
        self.assertEqual((c["same_day_ge1"], c["same_day_ge2"], c["no_other_flight"]), (1, 1, 1))
        # vehicle sizes (distinct flights): A 4, C 1, D 4
        self.assertEqual(c["vehicle_flights_bins"], {"1": 1, "2-3": 0, "4-9": 2, "10-29": 0, "30+": 0})
        p = s["groups"]["crash_pilot"]
        self.assertEqual((p["flights"], p["rules"]["ge1_within_365d"], p["rules"]["ge2_within_365d"]), (1, 1, 0))
        g = s["groups"]["good_great"]
        # F: day 10 none; day 20 gap 10; day 30 gaps 20, 10 (good/great flights are non-crash, so history)
        self.assertEqual((g["flights"], g["indexed"]), (3, 3))
        self.assertEqual((g["rules"]["ge1_within_365d"], g["rules"]["ge2_within_365d"], g["rules"]["ge3_within_365d"]),
                         (2, 1, 0))

    def test_slim2_filters_and_fields(self):
        e = {"vehicle_uuid": "u1", "sys_hw": "PX4FMU", "duration_s": 120.5, "log_date": "2026-03-05 10:00:00",
             "rating": "crash_sw_hw", "mav_type": "2", "ver_sw": "abc", "num_logged_errors": 2,
             "num_logged_warnings": 5}
        s = b.slim2(e)
        self.assertEqual((s["v"], s["rating"], s["errs"], s["warns"], s["ver"]), ("u1", "crash_sw_hw", 2.0, 5.0, "abc"))
        self.assertIsNone(b.slim2(dict(e, sys_hw="SITL")))
        self.assertIsNone(b.slim2(dict(e, duration_s=10)))
        self.assertIsNone(b.slim2(dict(e, vehicle_uuid="")))
        self.assertIsNone(b.slim2(dict(e, log_date="not a date")))

    def test_main_on_local_index(self):
        def ent(day, rating, dur):
            return {"vehicle_uuid": "u", "sys_hw": "PX4", "duration_s": dur, "log_date": "2026-01-%02d 00:00:00" % day,
                    "rating": rating, "mav_type": "2", "ver_sw": "x", "num_logged_errors": 0, "num_logged_warnings": 0}
        with tempfile.TemporaryDirectory(prefix="mv2-feas-p3b-test-") as d:
            idx = os.path.join(d, "index.json")
            with open(idx, "w") as f:
                json.dump([ent(1, "", 60.0), ent(9, "crash_sw_hw", 70.0)], f)
            out = os.path.join(d, "out")
            self.assertEqual(b.main(["--index", idx, "--out-dir", out]), 0)
            with open(os.path.join(out, "feas_p3b.json")) as f:
                res = json.load(f)
            self.assertTrue(res["ok"])
            self.assertEqual(res["groups"]["crash_sw_hw"]["rules"]["ge1_within_365d"], 1)
            self.assertEqual(res["groups"]["crash_sw_hw"]["rules"]["ge2_within_365d"], 0)
            self.assertNotIn("download", res)            # a local file is never downloaded


# ---------------------------------------------------------------- 0.2.1: complete downloads

PAYLOAD = json.dumps([{"k": i, "pad": "x" * 50} for i in range(2000)]).encode()
GZ = gzip.compress(PAYLOAD, mtime=0)


class FakeResp(io.BytesIO):
    def __init__(self, data, content_length=None):
        super().__init__(data)
        self.headers = {} if content_length is None else {"Content-Length": str(content_length)}


def opener_from(bodies, calls):
    """A stand-in for urlopen that serves the given (data, content_length) pairs in turn."""
    def op(req, timeout=None):
        calls.append(req.get_header("User-agent"))
        data, cl = bodies[min(len(calls) - 1, len(bodies) - 1)]
        return FakeResp(data, cl)
    return op


class TestDownload(unittest.TestCase):
    def test_file_is_complete(self):
        with tempfile.TemporaryDirectory(prefix="mv2-feas-p3b-test-") as d:
            p = os.path.join(d, "x")
            with open(p, "wb") as f:
                f.write(GZ)
            self.assertTrue(b.file_is_complete(p))
            self.assertTrue(b.file_is_complete(p, len(GZ)))
            self.assertFalse(b.file_is_complete(p, len(GZ) + 1))      # shorter than Content-Length
            with open(p, "wb") as f:
                f.write(GZ[: len(GZ) // 2])                            # truncated gzip, as on 2026-12-12
            self.assertFalse(b.file_is_complete(p))
            with open(p, "wb") as f:
                f.write(PAYLOAD)                                       # plain JSON, no length: accepted
            self.assertTrue(b.file_is_complete(p))
            with open(p, "wb") as f:
                pass
            self.assertFalse(b.file_is_complete(p))                    # empty file

    def test_retry_after_truncated_body(self):
        calls, waits = [], []
        op = opener_from([(GZ[:100], None), (GZ, len(GZ))], calls)
        with tempfile.TemporaryDirectory(prefix="mv2-feas-p3b-test-") as d:
            dest = os.path.join(d, "dbinfo.bin")
            info = b.fetch_to_file("https://example.invalid/dbinfo", dest, opener=op, sleep=waits.append)
            with open(dest, "rb") as f:
                self.assertEqual(gzip.decompress(f.read()), PAYLOAD)
        self.assertEqual(info["attempts"], 2)
        self.assertTrue(info["gzip"])
        self.assertEqual(info["bytes"], len(GZ))
        self.assertEqual(waits, [30])
        self.assertFalse(info["tries"][0]["complete"])
        self.assertIn("feasibility-b/0.2.1", calls[0])

    def test_gives_up_after_all_tries(self):
        calls, waits = [], []
        op = opener_from([(GZ[:100], None)], calls)
        with tempfile.TemporaryDirectory(prefix="mv2-feas-p3b-test-") as d:
            with self.assertRaises(RuntimeError):
                b.fetch_to_file("https://example.invalid/dbinfo", os.path.join(d, "x"), opener=op,
                                sleep=waits.append)
        self.assertEqual(len(calls), 4)
        self.assertEqual(waits, [30, 60, 120])

    def test_network_error_is_retried(self):
        calls, waits = [], []

        def op(req, timeout=None):
            calls.append(1)
            if len(calls) == 1:
                raise OSError("connection reset")
            return FakeResp(GZ, len(GZ))
        with tempfile.TemporaryDirectory(prefix="mv2-feas-p3b-test-") as d:
            info = b.fetch_to_file("https://example.invalid/dbinfo", os.path.join(d, "x"), opener=op,
                                   sleep=waits.append)
        self.assertEqual(info["attempts"], 2)
        self.assertIn("connection reset", info["tries"][0]["error"])

    def test_loaded_rows_from_downloaded_gzip(self):
        ents = [{"vehicle_uuid": "u", "sys_hw": "PX4", "duration_s": 60.0 + i, "log_date": "2026-01-%02d 00:00:00" % (i + 1),
                 "rating": "", "mav_type": "2", "ver_sw": "x", "num_logged_errors": 0, "num_logged_warnings": 0}
                for i in range(3)]
        with tempfile.TemporaryDirectory(prefix="mv2-feas-p3b-test-") as d:
            p = os.path.join(d, "dbinfo.bin")
            with open(p, "wb") as f:
                f.write(gzip.compress(json.dumps(ents).encode(), mtime=0))
            rows_, total = b.load_index2(p, None)
        self.assertEqual((total, len(rows_)), (3, 3))


if __name__ == "__main__":
    unittest.main()
