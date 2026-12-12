"""feas_p3b.py: second index-only feasibility count for MV2's program 3 (drone crash precursors).

Why a second count: feas_p3.py (0.1.0, run 2026-12-12) found that PX4 Flight Review's index carries no flight
start time (start_time_utc and vehicle_flight_time are absent), so the upload date is the only time basis, and that
only 47 of 246 crash_sw_hw logs have >= 3 earlier logs within 90 days. Before the plan is frozen or dropped, this
count answers, from the same one request and with NO flight log downloaded:

  * how many crash cases qualify under looser history rules (>= 1, 2, 3 earlier flights within 365 or 730 days, or
    at any time), after collapsing re-uploads of one flight;
  * how many crash logs sit in a batch uploaded on one day (their order cannot be known from the index);
  * how many vehicles stand behind the cases, and how long the vehicles' histories are.

Re-uploads: two entries of one vehicle with the same fingerprint (duration to 0.1 s, logged error and warning
counts, software version, vehicle type, hardware) are one flight; the earliest upload day is kept. Entries without a
duration are never collapsed.

It prints COUNTS ONLY. It deliberately computes no indicator value (no error or warning rates) so that nothing about
the outcome is seen before the plan is frozen. No vehicle ids, log ids or descriptions are written.
By MV2 of Munim, Inc. (mv2@munimtech.com); written with AI agents working in his name. Apache-2.0.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import traceback
import urllib.request
from collections import Counter, defaultdict

import feas_p3 as v1

__version__ = "0.2.0"
RULES = ((1, 365), (2, 365), (3, 365), (1, 730), (3, 90), (5, 180), (1, 36500), (3, 36500))
CONTROL_CAP = v1.CONTROL_CAP
GROUPS = (
    ("crash_sw_hw", lambda r: r["rating"] == v1.CRASH_HW),
    ("crash_pilot", lambda r: r["rating"] == v1.CRASH_PILOT),
    ("unsatisfactory", lambda r: r["rating"] == "unsatisfactory"),
    ("good_great", lambda r: r["rating"] in v1.GOOD),
)
SIZE_BINS = (("1", 1, 1), ("2-3", 2, 3), ("4-9", 4, 9), ("10-29", 10, 29), ("30+", 30, 10 ** 9))


def rule_key(k, d):
    return "ge%d_within_%s" % (k, "any" if d >= 36500 else "%dd" % d)


def slim2(e):
    """One index entry reduced to what the counts need; None when the entry is not eligible (same rules as v1)."""
    s = v1.slim(e)
    if s is None:
        return None
    return {"v": s["v"], "up": s["up"], "rating": s["rating"], "mav": s["mav"], "dur": s["dur"],
            "errs": v1.num(e.get("num_logged_errors")), "warns": v1.num(e.get("num_logged_warnings")),
            "ver": str(e.get("ver_sw") or ""), "hw": str(e.get("sys_hw") or "")}


def fingerprint(r, n):
    if r["dur"] is None:
        return ("unique", n)
    return (round(r["dur"], 1), r["errs"], r["warns"], r["ver"], r["mav"], r["hw"])


def merge_rating(copies):
    """The rating of a flight that was uploaded more than once: a crash rating on any copy wins (crash_sw_hw before
    crash_pilot, earliest copy first); otherwise the earliest non-empty rating; otherwise empty."""
    crash = [c for c in copies if c["rating"].startswith("crash")]
    if crash:
        sw = [c for c in crash if c["rating"] == v1.CRASH_HW]
        return min(sw or crash, key=lambda c: c["up"])["rating"]
    rated = [c for c in copies if c["rating"] and c["rating"] not in ("(none)", "none")]
    if rated:
        return min(rated, key=lambda c: c["up"])["rating"]
    return ""


def dedupe(rows_v):
    """One vehicle's entries -> (distinct flights sorted by upload day, number of entries collapsed)."""
    by_fp = defaultdict(list)
    for n, r in enumerate(rows_v):
        by_fp[fingerprint(r, n)].append(r)
    flights = []
    for copies in by_fp.values():
        first = min(copies, key=lambda c: c["up"])
        f = dict(first)
        f["rating"] = merge_rating(copies)
        flights.append(f)
    flights.sort(key=lambda r: (r["up"], r["dur"] if r["dur"] is not None else -1.0))
    return flights, len(rows_v) - len(flights)


def history_gaps(flights, i):
    """For flight i: the gaps in days to every EARLIER non-crash flight (strictly earlier upload day), and the number
    of other non-crash flights uploaded on the same day (order unknown from the index)."""
    t0 = flights[i]["up"]
    gaps, same = [], 0
    for j, g in enumerate(flights):
        if j == i or g["rating"].startswith("crash"):
            continue
        gap = t0 - g["up"]
        if gap > 0:
            gaps.append(gap)
        elif gap == 0:
            same += 1
    return gaps, same


def cap_indices(idxs, cap):
    """At most `cap` indices, evenly spaced, first and last kept."""
    if len(idxs) <= cap:
        return list(idxs)
    return [idxs[round(k * (len(idxs) - 1) / (cap - 1))] for k in range(cap)]


def size_bin(n):
    for name, lo, hi in SIZE_BINS:
        if lo <= n <= hi:
            return name
    return "?"


def summarise2(rows):
    by_v = defaultdict(list)
    for r in rows:
        by_v[r["v"]].append(r)
    res = {name: {"logs_rated_raw": 0, "flights": 0, "vehicles": 0, "indexed": 0,
                  "rules": {rule_key(k, d): 0 for k, d in RULES},
                  "vehicles_with_rule": {rule_key(k, d): 0 for k, d in RULES},
                  "same_day_ge1": 0, "same_day_ge2": 0, "no_other_flight": 0,
                  "vehicle_flights_bins": {b[0]: 0 for b in SIZE_BINS},
                  "max_cases_one_vehicle": 0} for name, _ in GROUPS}
    removed_total = 0
    for rows_v in by_v.values():
        flights, removed = dedupe(rows_v)
        removed_total += removed
        for name, pred in GROUPS:
            c = res[name]
            c["logs_rated_raw"] += sum(1 for r in rows_v if pred(r))
            idxs = [i for i, r in enumerate(flights) if pred(r)]
            c["flights"] += len(idxs)
            if not idxs:
                continue
            c["vehicles"] += 1
            c["max_cases_one_vehicle"] = max(c["max_cases_one_vehicle"], len(idxs))
            if name == "good_great":
                idxs = cap_indices(idxs, CONTROL_CAP)
            seen_rule = set()
            for i in idxs:
                c["indexed"] += 1
                gaps, same = history_gaps(flights, i)
                for k, d in RULES:
                    if sum(1 for x in gaps if x <= d) >= k:
                        key = rule_key(k, d)
                        c["rules"][key] += 1
                        seen_rule.add(key)
                if same >= 1:
                    c["same_day_ge1"] += 1
                if same >= 2:
                    c["same_day_ge2"] += 1
                if len(flights) == 1:
                    c["no_other_flight"] += 1
                c["vehicle_flights_bins"][size_bin(len(flights))] += 1
            for key in seen_rule:
                c["vehicles_with_rule"][key] += 1
    return {"eligible_entries": len(rows), "vehicles": len(by_v), "reupload_entries_collapsed": removed_total,
            "groups": res, "control_cap_per_vehicle": CONTROL_CAP,
            "rules": ["at least %d earlier flights within %s" % (k, "any time" if d >= 36500 else "%d days" % d)
                      for k, d in RULES]}


def load_index2(path_or_url, ijson_mod=None):
    if path_or_url.startswith("https://"):
        req = urllib.request.Request(path_or_url, headers={"User-Agent": v1.UA.replace("feasibility/0.1.0", "feasibility-b/" + __version__)})
        f = urllib.request.urlopen(req, timeout=900)
    else:
        f = open(path_or_url, "rb")
    rows, total = [], 0
    with f:
        stream = v1.open_stream(f)
        if ijson_mod is not None:
            items = ijson_mod.items(stream, "item")
        else:
            items = json.loads(stream.read().decode("utf-8"))
        for e in items:
            total += 1
            s = slim2(e)
            if s is not None:
                rows.append(s)
    return rows, total


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--index", default=v1.DBINFO, help="https URL or a local file (tests)")
    ap.add_argument("--out-dir", default="/out")
    a = ap.parse_args(argv)
    os.makedirs(a.out_dir, exist_ok=True)
    res = {"feas_p3b": __version__, "started": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "ok": False,
           "min_duration_s": v1.MIN_DUR_S}
    try:
        try:
            import ijson
        except ImportError:
            ijson = None
        rows, total = load_index2(a.index, ijson)
        res["index_entries"] = total
        res.update(summarise2(rows))
        res["ok"] = True
    except Exception:
        res["error"] = traceback.format_exc()[-3000:]
    res["finished"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    with open(os.path.join(a.out_dir, "feas_p3b.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(res, f, indent=1)
        f.write("\n")
    print(json.dumps({k: res.get(k) for k in ("ok", "index_entries", "eligible_entries", "vehicles", "error")}))
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
