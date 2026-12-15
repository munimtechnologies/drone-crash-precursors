"""run_p3.py: the runner of MV2's drone-crash-precursors study (program 3; DRAFT-PLAN-P3.md revision 3).

What it does, in order:
1. Downloads PX4 Flight Review's public index completely (https://review.px4.io/dbinfo; feas_p3b.fetch_to_file)
   and builds the cohort with cohort_p3.build_cohort: case, pilot-crash and control vehicles, each with its last
   up to 3 history flights. Writes out/cohort_counts_p3.json (counts only).
2. For every vehicle, in a hash order that does not depend on its group, reads each history log (one request
   every --delay seconds; at most --read-bytes of each; stops on HTTP 403/429/444 and when --budget-min is spent)
   and measures it with health.py (MV2's px4-log-health 0.1.0, written before this study): in-flight vibration
   metric, accelerometer clipping per minute, share of time with a motor at full command.
   The index flight itself (the crash, or the control's good flight) is never requested.
3. Appends one row per history log to out/rows_p3.jsonl as it goes (hashed ids only), then writes
   out/summary_p3.json (how the reads went, per group). It grades nothing: that is grade_p3.py's job.

    python run_p3.py --out-dir /out

By MV2 of Munim, Inc. (mv2@munimtech.com); written with AI agents working in his name. Apache-2.0.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
import time
import traceback
import urllib.error
import urllib.request
import zlib

import cohort_p3 as co
import feas_p3 as v1
import feas_p3b as b

__version__ = "0.1.0"
DOWNLOAD = "https://review.px4.io/download?log=%s"
UA = "mv2-crash-precursors/%s (MV2 of Munim, Inc.; mv2@munimtech.com; research on public logs)" % __version__
ULOG_MAGIC = b"ULog\x01\x12\x35"
READ_BYTES = 40000000   # bytes read per log at most (a longer log is measured on its first part)
DELAY_S = 6.0
BUDGET_MIN = 540.0
HEALTH_KEYS = ("flight_s", "vib_median", "clip_per_min", "sat_share", "multicopter")


class Blocked(Exception):
    pass


def now():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def write_json(path, obj):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(obj, f, indent=1, default=str)
        f.write("\n")


def load_index(path_or_url, ijson_mod=None, download_info=None):
    """(slim3 rows, number of index entries). A URL is first downloaded completely to a temporary file."""
    if path_or_url.startswith("https://"):
        with tempfile.TemporaryDirectory(prefix="mv2-p3-dl-") as d:
            local = os.path.join(d, "dbinfo.bin")
            info = b.fetch_to_file(path_or_url, local, ua=UA)
            if download_info is not None:
                download_info.update(info)
            return load_index(local, ijson_mod)
    rows, total = [], 0
    with open(path_or_url, "rb") as f:
        stream = v1.open_stream(f)
        if ijson_mod is not None:
            items = ijson_mod.items(stream, "item")
        else:
            items = json.loads(stream.read().decode("utf-8"))
        for e in items:
            total += 1
            s = co.slim3(e)
            if s is not None:
                rows.append(s)
    return rows, total


def fetch_head(log_id, read_bytes=READ_BYTES):
    """('ok', bytes) for the first read_bytes of one public log, or (status, None). Raises Blocked on 403/429/444.
    Same request pattern as drone-battery-fleet's run_pilot.fetch_head."""
    req = urllib.request.Request(DOWNLOAD % log_id, headers={"User-Agent": UA,
                                                              "Range": "bytes=0-%d" % (read_bytes - 1)})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=300) as resp:
                parts, n = [], 0
                while n < read_bytes:
                    chunk = resp.read(min(1 << 20, read_bytes - n))
                    if not chunk:
                        break
                    parts.append(chunk)
                    n += len(chunk)
                data = b"".join(parts)
            if data[:2] == b"\x1f\x8b":
                data = zlib.decompressobj(16 + zlib.MAX_WBITS).decompress(data, read_bytes)
            if data[:7] != ULOG_MAGIC:
                return "not a ULog", None
            return "ok", data
        except urllib.error.HTTPError as exc:
            if exc.code in (403, 429, 444):
                raise Blocked("HTTP %d" % exc.code)
            if 400 <= exc.code < 500:
                return "http %d" % exc.code, None
            time.sleep(min(30 * 2 ** attempt, 120))
        except (urllib.error.URLError, TimeoutError, ConnectionError, OSError):
            time.sleep(15)
    return "failed", None


def measure(data):
    """health.py's reading of one log given as bytes: {'health_ok', 'health_reason', and HEALTH_KEYS when present}."""
    import health
    with tempfile.TemporaryDirectory(prefix="mv2-p3-log-") as d:
        p = os.path.join(d, "log.ulg")
        with open(p, "wb") as f:
            f.write(data)
        r = health.measure_health(health.read_health(p))
    out = {"health_ok": bool(r.get("health_ok")), "health_reason": r.get("health_reason")}
    for k in HEALTH_KEYS:
        if k in r:
            out[k] = r[k]
    return out


def row_of(vehicle, j, hist, status, m=None, nbytes=None, read_bytes=READ_BYTES):
    """One output row for history log j of a vehicle. No vehicle id and no log id, only salted hashes."""
    m = m or {}
    row = {"vh": vehicle["vh"], "group": vehicle["group"], "mav": vehicle["mav"], "k": vehicle["k"], "j": j,
           "lh": co.sha("log|" + hist["id"])[:12], "gap_d": hist["gap_d"], "status": status,
           "health_ok": bool(m.get("health_ok")), "health_reason": m.get("health_reason"),
           "msg_per_min": hist.get("msg_per_min"), "bytes": nbytes,
           "truncated": bool(nbytes is not None and nbytes >= read_bytes)}
    for k in HEALTH_KEYS:
        row[k] = m.get(k)
    return row


def read_counts(rows):
    out = {}
    for g in co.GROUPS:
        rs = [r for r in rows if r["group"] == g]
        out[g] = {"logs_attempted": len(rs), "logs_read": sum(1 for r in rs if r["status"] == "ok"),
                  "logs_measured": sum(1 for r in rs if r["health_ok"]),
                  "vehicles_attempted": len({r["vh"] for r in rs}),
                  "vehicles_measured": len({r["vh"] for r in rs if r["health_ok"]})}
    return out


def run_logs(vehicles, rows_path, fetch=fetch_head, measure_fn=measure, delay=DELAY_S, budget_min=BUDGET_MIN,
             read_bytes=READ_BYTES, sleep=time.sleep, clock=time.time, say=print):
    """Reads and measures every history log; returns (rows, why it stopped or None)."""
    rows, stopped, first = [], None, True
    t0 = clock()
    with open(rows_path, "w", encoding="utf-8", newline="\n") as f:
        for vehicle in vehicles:
            for j, hist in enumerate(vehicle["history"]):
                if clock() - t0 > budget_min * 60:
                    stopped = "budget"
                    break
                if not first:
                    sleep(delay)
                first = False
                try:
                    status, data = fetch(hist["id"], read_bytes)
                except Blocked as exc:
                    stopped = "blocked: %s" % exc
                    break
                m, nbytes = None, None
                if data is not None:
                    nbytes = len(data)
                    try:
                        m = measure_fn(data)
                    except Exception as exc:                  # noqa: BLE001  one unreadable log must not stop the run
                        status = "parse error: %s" % type(exc).__name__
                    data = None
                row = row_of(vehicle, j, hist, status, m, nbytes, read_bytes)
                rows.append(row)
                f.write(json.dumps(row, default=str) + "\n")
                f.flush()
                say(json.dumps({"n": len(rows), "status": status, "measured": row["health_ok"]}), flush=True)
            if stopped:
                break
    return rows, stopped


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--index", default=v1.DBINFO, help="https URL or a local file (tests)")
    ap.add_argument("--out-dir", default="/out")
    ap.add_argument("--read-bytes", type=int, default=READ_BYTES)
    ap.add_argument("--delay", type=float, default=DELAY_S)
    ap.add_argument("--budget-min", type=float, default=BUDGET_MIN)
    ap.add_argument("--max-controls", type=int, default=co.MAX_CONTROLS)
    ap.add_argument("--cohort-only", action="store_true", help="write the cohort counts and stop (no log is read)")
    a = ap.parse_args(argv)
    os.makedirs(a.out_dir, exist_ok=True)
    res = {"run_p3": __version__, "cohort_p3": co.__version__, "feas_p3b": b.__version__, "started": now(),
           "args": vars(a), "ok": False}
    rows, dl = [], {}
    try:
        try:
            import ijson
        except ImportError:
            ijson = None
        index_rows, total = load_index(a.index, ijson, dl)
        vehicles, counts = co.build_cohort(index_rows, a.max_controls)
        del index_rows
        counts["index_entries"] = total
        counts["download"] = dl
        write_json(os.path.join(a.out_dir, "cohort_counts_p3.json"), counts)
        res["cohort"] = counts["groups"]
        res["logs_planned"] = sum(v["k"] for v in vehicles)
        print(json.dumps({"index_entries": total, "vehicles": len(vehicles), "logs_planned": res["logs_planned"]}),
              flush=True)
        if a.cohort_only:
            res["stopped"] = "cohort-only"
        else:
            rows, res["stopped"] = run_logs(vehicles, os.path.join(a.out_dir, "rows_p3.jsonl"), delay=a.delay,
                                            budget_min=a.budget_min, read_bytes=a.read_bytes)
        res["ok"] = True
    except Exception:                                          # noqa: BLE001  write the report even on failure
        res["error"] = traceback.format_exc()[-3000:]
        print(res["error"], flush=True)
    res["read"] = read_counts(rows)
    res["finished"] = now()
    write_json(os.path.join(a.out_dir, "summary_p3.json"), res)
    print(json.dumps({"ok": res["ok"], "stopped": res.get("stopped"), "read": res["read"]}), flush=True)
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
