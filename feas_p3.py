"""feas_p3.py: index-only feasibility count for MV2's program 3 (drone crash precursors).

Question of program 3: do the earlier, ordinary flights of a drone carry signs (vibration, motor
saturation, battery sag, estimator trouble) of a later crash that its owner blamed on hardware or
software, compared with vehicles that did not crash and with crashes the owner blamed on the pilot?

Before any plan is written, this job counts, from PX4 Flight Review's public index alone
(https://review.px4.io/dbinfo, ONE request, no flight log is downloaded), how many crash logs have
enough earlier logs of the same vehicle to study, under both time bases the index offers (the upload
date and, where present, the flight's own start time). It also measures how often the two time bases
disagree, which is what blurred the battery study B.

Outputs only counts (no vehicle ids, no log ids, no descriptions): <out>/feas_p3.json.
By MV2 of Munim, Inc. (mv2@munimtech.com); written with AI agents working in his name. Apache-2.0.
"""

from __future__ import annotations

import argparse
import datetime as dt
import gzip
import json
import os
import sys
import time
import traceback
import urllib.request
from collections import Counter, defaultdict

__version__ = "0.1.0"
DBINFO = "https://review.px4.io/dbinfo"
UA = "mv2-crash-precursor-feasibility/%s (MV2 of Munim, Inc.; mv2@munimtech.com; research on public logs)" % __version__
GZIP_MAGIC = b"\x1f\x8b"
CRASH_HW = "crash_sw_hw"
CRASH_PILOT = "crash_pilot"
GOOD = ("good", "great")
WINDOWS = ((3, 90), (5, 180), (8, 365))     # (at least k earlier logs, within d days before the index log)
MIN_DUR_S = 30
CONTROL_CAP = 20                             # good/great index logs per vehicle, evenly spaced, when it has more


# ---------------------------------------------------------------- reading the index

def open_stream(f):
    head = f.read(2)

    class Prefixed:
        def __init__(self, h, g):
            self.h, self.g = h, g

        def read(self, n=-1):
            if n is None or n < 0:
                out, self.h = self.h + self.g.read(), b""
                return out
            if self.h:
                out, self.h = self.h[:n], self.h[n:]
                if len(out) < n:
                    out += self.g.read(n - len(out))
                return out
            return self.g.read(n)

    rest = Prefixed(head, f)
    return gzip.GzipFile(fileobj=rest, mode="rb") if head == GZIP_MAGIC else rest


def num(x):
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if v == v else None


def day_of(s):
    try:
        return dt.date.fromisoformat(str(s)[:10]).toordinal()
    except ValueError:
        return None


def start_day(x):
    """The flight's own start time (unix seconds) as a day ordinal; None when absent, zero or implausible."""
    v = num(x)
    if v is None or v < 1262304000 or v > 2051222400:   # 2010-01-01 .. 2035-01-01
        return None
    return dt.datetime.fromtimestamp(v, dt.timezone.utc).date().toordinal()


def slim(e):
    """One index entry reduced to what the counts need. Returns None for entries that are not eligible."""
    vid = e.get("vehicle_uuid") or ""
    hw = str(e.get("sys_hw") or "")
    if not vid or "SITL" in hw.upper():
        return None
    dur = num(e.get("duration_s"))
    if dur is not None and dur < MIN_DUR_S:
        return None
    up = day_of(e.get("log_date"))
    if up is None:
        return None
    labels = e.get("error_labels") or []
    return {"v": vid, "up": up, "st": start_day(e.get("start_time_utc")), "rating": str(e.get("rating") or ""),
            "mav": str(e.get("mav_type") or ""), "dur": dur, "vft": num(e.get("vehicle_flight_time")),
            "labels": len(labels) if isinstance(labels, list) else 0}


# ---------------------------------------------------------------- the counts (pure)

def history_counts(group, idx, basis):
    """For log idx of one vehicle's group, the number of earlier non-crash logs within each window, on a basis
    ('up' upload day, 'st' flight start day). Logs with the same vehicle_flight_time as the index log, or as each
    other, count once (re-uploads). Returns None when the index log has no day on that basis."""
    t0 = group[idx][basis]
    if t0 is None:
        return None
    seen_vft = set()
    if group[idx]["vft"] is not None:
        seen_vft.add(group[idx]["vft"])
    gaps = []
    for j, g in enumerate(group):
        if j == idx or g[basis] is None or g["rating"].startswith("crash"):
            continue
        gap = t0 - g[basis]
        if gap <= 0:
            continue
        if g["vft"] is not None:
            if g["vft"] in seen_vft:
                continue
            seen_vft.add(g["vft"])
        gaps.append(gap)
    return {"%d_in_%d" % (k, d): sum(1 for x in gaps if x <= d) >= k for k, d in WINDOWS}


def summarise(rows):
    by_v = defaultdict(list)
    for r in rows:
        by_v[r["v"]].append(r)
    out = {"eligible_logs": len(rows), "vehicles": len(by_v),
           "ratings": dict(Counter(r["rating"] or "(none)" for r in rows).most_common()),
           "start_time_present": sum(1 for r in rows if r["st"] is not None),
           "vft_present": sum(1 for r in rows if r["vft"] is not None)}
    both = [r for r in rows if r["st"] is not None]
    lag = Counter()
    for r in both:
        d = r["up"] - r["st"]
        if d < -1:
            lag["start_after_upload"] += 1
        elif d <= 1:
            lag["within_1_day"] += 1
        elif d <= 30:
            lag["2_30"] += 1
        elif d <= 365:
            lag["31_365"] += 1
        else:
            lag["over_365"] += 1
    out["upload_minus_start_days"] = dict(lag)
    groups = {"crash_sw_hw": lambda r: r["rating"] == CRASH_HW,
              "crash_pilot": lambda r: r["rating"] == CRASH_PILOT,
              "good_great": lambda r: r["rating"] in GOOD}
    res = {}
    for name, pred in groups.items():
        c = Counter()
        mav = Counter()
        for vid, g in by_v.items():
            idxs = [i for i, r in enumerate(g) if pred(r)]
            c["logs"] += len(idxs)
            if name == "good_great" and len(idxs) > CONTROL_CAP:   # keep big test vehicles from dominating / O(n^2)
                idxs = [idxs[round(k * (len(idxs) - 1) / (CONTROL_CAP - 1))] for k in range(CONTROL_CAP)]
            for i in idxs:
                r = g[i]
                c["indexed"] += 1
                for basis in ("up", "st"):
                    h = history_counts(g, i, basis)
                    if h is None:
                        continue
                    c["%s_has_day" % basis] += 1
                    for key, ok in h.items():
                        if ok:
                            c["%s_%s" % (basis, key)] += 1
                    if basis == "st" and h["3_in_90"]:
                        mav[r["mav"] or "(none)"] += 1
                if any(x is not r and x["up"] > r["up"] for x in g):
                    c["vehicle_has_later_logs"] += 1
        res[name] = dict(c)
        res[name]["st_3_in_90_by_type"] = dict(mav.most_common(8))
        res[name]["vehicles"] = sum(1 for g in by_v.values() if any(pred(r) for r in g))
    out["groups"] = res
    out["control_cap_per_vehicle"] = CONTROL_CAP
    return out


# ---------------------------------------------------------------- job

def load_index(path_or_url, ijson_mod=None):
    if path_or_url.startswith("https://"):
        req = urllib.request.Request(path_or_url, headers={"User-Agent": UA})
        f = urllib.request.urlopen(req, timeout=900)
    else:
        f = open(path_or_url, "rb")
    rows, total, keys = [], 0, Counter()
    with f:
        stream = open_stream(f)
        if ijson_mod is not None:
            items = ijson_mod.items(stream, "item")
        else:
            items = json.loads(stream.read().decode("utf-8"))
        for e in items:
            total += 1
            if total <= 2000:
                keys.update(e.keys())
            s = slim(e)
            if s is not None:
                rows.append(s)
    return rows, total, dict(keys)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--index", default=DBINFO, help="https URL or a local file (tests)")
    ap.add_argument("--out-dir", default="/out")
    a = ap.parse_args(argv)
    os.makedirs(a.out_dir, exist_ok=True)
    res = {"feas_p3": __version__, "started": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "ok": False,
           "windows": ["at least %d earlier logs within %d days" % w for w in WINDOWS], "min_duration_s": MIN_DUR_S}
    try:
        try:
            import ijson                       # streaming keeps memory small on the 500k-entry index
        except ImportError:
            ijson = None
        rows, total, keys = load_index(a.index, ijson)
        res["index_entries"] = total
        res["keys_in_first_2000"] = keys
        res.update(summarise(rows))
        res["ok"] = True
    except Exception:                          # write the report even on failure
        res["error"] = traceback.format_exc()[-3000:]
    res["finished"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    with open(os.path.join(a.out_dir, "feas_p3.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(res, f, indent=1)
        f.write("\n")
    print(json.dumps({k: res.get(k) for k in ("ok", "index_entries", "eligible_logs", "vehicles", "error")}))
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
