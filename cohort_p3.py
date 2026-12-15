"""cohort_p3.py: who is in MV2's drone-crash-precursors study (program 3), from the public index alone.

Pure functions on PX4 Flight Review index entries (https://review.px4.io/dbinfo). No flight log is read here.

Rules (DRAFT-PLAN-P3.md, revision 3 of 2026-12-15):

  * Flights: one vehicle's index entries with re-uploads collapsed (feas_p3b.dedupe), ordered by upload day.
  * History of a flight: the last up to 3 non-crash flights of the same vehicle uploaded on a strictly earlier day,
    at most 365 days before it. Flights uploaded on the same day are never history (their order is unknown).
  * Case vehicle: has a flight rated crash_sw_hw with at least one history flight. Its index flight is the FIRST
    such crash. One case per vehicle.
  * Pilot vehicle (falsification group): no crash_sw_hw flight at all, and a flight rated crash_pilot with at least
    one history flight (the first such).
  * Control vehicle: no crash-rated flight at all, and a good or great flight with at least one history flight. Its
    index flight is the qualifying good/great flight first in a fixed hash order. At most MAX_CONTROLS vehicles, in
    hash order of the vehicle id.
  * The index flight itself is never read; only history flights are.

By MV2 of Munim, Inc. (mv2@munimtech.com); written with AI agents working in his name. Apache-2.0.
"""

from __future__ import annotations

import hashlib
from collections import Counter, defaultdict

import feas_p3 as v1
import feas_p3b as b

__version__ = "0.1.0"
WINDOW_D = 365          # days before the index flight in which history flights are taken
MAX_HISTORY = 3         # history flights per vehicle, nearest first
MAX_CONTROLS = 250      # control vehicles at most (hash order)
MIN_MSG_DUR_S = 30.0    # a history flight needs this log duration for its message rate
SALT = "mv2-crash-precursors-p3"
GROUPS = ("case", "pilot", "control")


def sha(s):
    return hashlib.sha256((SALT + "|" + str(s)).encode("utf-8")).hexdigest()


def slim3(e):
    """One index entry reduced to what the cohort needs (feas_p3b.slim2 plus the log id); None when not eligible."""
    s = b.slim2(e)
    if s is None:
        return None
    s["id"] = str(e.get("log_id") or "")
    return s


def flights_by_vehicle(rows):
    """{vehicle id: its distinct flights sorted by upload day} (re-uploads collapsed, earliest copy kept)."""
    by_v = defaultdict(list)
    for r in rows:
        by_v[r["v"]].append(r)
    return {v: b.dedupe(rs)[0] for v, rs in by_v.items()}


def history(flights, i, window=WINDOW_D, max_logs=MAX_HISTORY):
    """The history flights of flight i: non-crash, uploaded 1..window days before it, with a log id; nearest first."""
    t0 = flights[i]["up"]
    cand = [g for j, g in enumerate(flights)
            if j != i and not g["rating"].startswith("crash") and 0 < t0 - g["up"] <= window and g.get("id")]
    cand.sort(key=lambda g: (-g["up"], g["id"]))
    return cand[:max_logs]


def msg_per_min(flight):
    """Logged errors plus warnings per minute of log, from the index; None when the index lacks a figure."""
    dur, errs, warns = flight.get("dur"), flight.get("errs"), flight.get("warns")
    if dur is None or dur < MIN_MSG_DUR_S or errs is None or warns is None:
        return None
    return round((errs + warns) / (dur / 60.0), 4)


def vehicle_entry(v, flights):
    """The vehicle's place in the study, or None. See the module text for the rules."""
    hw = [i for i, f in enumerate(flights) if f["rating"] == v1.CRASH_HW]
    pilot = [i for i, f in enumerate(flights) if f["rating"] == v1.CRASH_PILOT]
    if hw:
        group, idxs = "case", hw
    elif pilot:
        group, idxs = "pilot", pilot
    elif any(f["rating"].startswith("crash") for f in flights):
        return None
    else:
        group = "control"
        idxs = [i for i, f in enumerate(flights) if f["rating"] in v1.GOOD]
        idxs.sort(key=lambda i: sha("%s|%s|%d" % (v, flights[i].get("id") or "", i)))
    for i in idxs:                      # crashes: upload order (the first qualifying); controls: hash order
        h = history(flights, i)
        if h:
            f = flights[i]
            return {"v": v, "vh": sha(v)[:12], "group": group, "mav": f["mav"], "k": len(h),
                    "history": [{"id": g["id"], "gap_d": f["up"] - g["up"], "msg_per_min": msg_per_min(g)}
                                for g in h]}
    return None


def build_cohort(rows, max_controls=MAX_CONTROLS):
    """(vehicles in a label-blind hash order, counts). `rows` are slim3 entries."""
    groups = {g: [] for g in GROUPS}
    for v, flights in flights_by_vehicle(rows).items():
        e = vehicle_entry(v, flights)
        if e is not None:
            groups[e["group"]].append(e)
    for g in GROUPS:
        groups[g].sort(key=lambda e: sha(e["v"]))
    eligible_controls = len(groups["control"])
    groups["control"] = groups["control"][:max_controls]
    counts = {"cohort_p3": __version__, "window_d": WINDOW_D, "max_history": MAX_HISTORY,
              "max_controls": max_controls, "eligible_control_vehicles": eligible_controls, "groups": {}}
    for g in GROUPS:
        es = groups[g]
        counts["groups"][g] = {
            "vehicles": len(es),
            "history_logs": sum(e["k"] for e in es),
            "by_history_logs": {str(k): n for k, n in sorted(Counter(e["k"] for e in es).items())},
            "by_mav_type": dict(Counter(e["mav"] or "(none)" for e in es).most_common()),
        }
    vehicles = sorted(groups["case"] + groups["pilot"] + groups["control"], key=lambda e: sha(e["v"]))
    return vehicles, counts
