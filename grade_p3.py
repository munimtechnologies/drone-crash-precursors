"""grade_p3.py: grades MV2's drone-crash-precursors study (program 3) from the per-log rows run_p3.py wrote.

Pure standard library. Everything here is fixed by DRAFT-PLAN-P3.md (revision 3, 2026-12-15) before any flight log
is read:

  * Per vehicle and indicator: the median over the vehicle's measured history logs.
    Indicators (higher is worse): vib = in-flight vibration metric (median, m/s^2), clip = accelerometer clipping
    events per minute in flight, sat = share of in-flight samples with a motor at full command (multicopters),
    msg = logged errors plus warnings per minute (from the index).
  * Score of a vehicle: each indicator is turned into a percentile mid-rank among ALL measured vehicles that have
    it (cases, controls and pilot-crash vehicles together, labels not used); the score is the vehicle's highest
    percentile raised to the number of indicators it has (so vehicles with more indicators are not favoured).
  * P1: case vehicles score higher than control vehicles. One-sided permutation test, labels permuted within
    vehicle type, 20,000 permutations, fixed seed. Holds if p < 0.05 AND the AUC is at least 0.60.
    Graded only with at least 30 measured cases and 60 measured controls ("too few" otherwise).
  * P2: case vehicles score higher than pilot-crash vehicles (same test); graded only with at least 30 measured
    cases and 12 measured pilot vehicles.
  * D1 (descriptive): per indicator, the share of each group above the controls' 90th percentile, with Wilson
    intervals; the AUC per indicator; the same test with the mean percentile as the score.

    python grade_p3.py --rows rows_p3.jsonl --out-dir out

By MV2 of Munim, Inc. (mv2@munimtech.com); written with AI agents working in his name. Apache-2.0.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import random
import sys
from bisect import bisect_left, bisect_right

__version__ = "0.1.0"
INDICATORS = ("vib", "clip", "sat", "msg")
ROW_KEYS = {"vib": "vib_median", "clip": "clip_per_min", "sat": "sat_share", "msg": "msg_per_min"}
N_PERM = 20000
SEED = 20261215
ALPHA = 0.05
MIN_AUC = 0.60
MIN_CASES = 30
MIN_CONTROLS = 60
MIN_PILOT = 12
FLAG_Q = 0.90


def median(xs):
    s = sorted(xs)
    n = len(s)
    if n == 0:
        return None
    return s[n // 2] if n % 2 else 0.5 * (s[n // 2 - 1] + s[n // 2])


def is_num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and x == x and abs(x) != float("inf")


def vehicle_values(log_rows):
    """One record per vehicle: its group, type and the median of each indicator over its measured history logs."""
    by = {}
    for r in log_rows:
        d = by.setdefault(r["vh"], {"vh": r["vh"], "group": r["group"], "mav": r.get("mav") or "", "logs": 0,
                                    "measured": 0, "vals": {i: [] for i in INDICATORS}, "gaps": []})
        d["logs"] += 1
        if not r.get("health_ok"):
            continue
        d["measured"] += 1
        if is_num(r.get("gap_d")):
            d["gaps"].append(r["gap_d"])
        for i in INDICATORS:
            x = r.get(ROW_KEYS[i])
            if is_num(x):
                d["vals"][i].append(float(x))
    out = []
    for vh in sorted(by):
        d = by[vh]
        out.append({"vh": vh, "group": d["group"], "mav": d["mav"], "logs": d["logs"], "measured": d["measured"],
                    "ind": {i: median(d["vals"][i]) for i in INDICATORS if d["vals"][i]},
                    "nearest_gap_d": min(d["gaps"]) if d["gaps"] else None})
    return out


def midranks(values):
    """Percentile mid-ranks in (0, 1): (number smaller + half the number equal, itself included) / n."""
    s = sorted(values)
    n = len(s)
    return [(bisect_left(s, x) + 0.5 * (bisect_right(s, x) - bisect_left(s, x))) / n for x in values]


def scores(vehicles, mode="max"):
    """{vh: score} for vehicles with at least one indicator. mode 'max': highest percentile ** number of indicators;
    mode 'mean': mean percentile."""
    ranks = {v["vh"]: {} for v in vehicles}
    for i in INDICATORS:
        have = [v for v in vehicles if i in v["ind"]]
        for v, r in zip(have, midranks([v["ind"][i] for v in have])):
            ranks[v["vh"]][i] = r
    out = {}
    for v in vehicles:
        r = ranks[v["vh"]]
        if not r:
            continue
        out[v["vh"]] = max(r.values()) ** len(r) if mode == "max" else sum(r.values()) / len(r)
    return out


def auc(a, b):
    """P(a value of `a` is above a value of `b`) + half the ties; None when a group is empty."""
    if not a or not b:
        return None
    sb = sorted(b)
    tot = 0.0
    for x in a:
        lo, hi = bisect_left(sb, x), bisect_right(sb, x)
        tot += lo + 0.5 * (hi - lo)
    return tot / (len(a) * len(sb))


def perm_test(items, a_label, n_perm=N_PERM, seed=SEED):
    """One-sided permutation p-value that the `a_label` items score higher than the others.
    items: [(label, stratum, score)]. Labels are permuted within strata; the statistic is the sum of the a-scores
    over strata that hold both labels. Returns (p or None, number of informative strata)."""
    strata = {}
    for lab, st, s in items:
        strata.setdefault(str(st), []).append((lab == a_label, float(s)))
    blocks, obs = [], 0.0
    for st in sorted(strata):
        xs = strata[st]
        na = sum(1 for is_a, _ in xs if is_a)
        if 0 < na < len(xs):
            blocks.append((na, [s for _, s in xs]))
            obs += sum(s for is_a, s in xs if is_a)
    if not blocks:
        return None, 0
    rng = random.Random(seed)
    hits = 0
    for _ in range(n_perm):
        t = 0.0
        for na, sc in blocks:
            t += sum(rng.sample(sc, na))
        if t >= obs - 1e-12:
            hits += 1
    return (1 + hits) / (1 + n_perm), len(blocks)


def wilson(k, n, z=1.96):
    if n == 0:
        return None
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(max(0.0, c - h), 4), round(min(1.0, c + h), 4)]


def pctl(xs, q=FLAG_Q):
    """Nearest-rank percentile: the value at position ceil(q * n) of the sorted list (1-based)."""
    s = sorted(xs)
    return s[max(0, math.ceil(round(q * len(s), 9)) - 1)]     # round: 0.9 * 110 is 99.00000000000001 in floats


def compare(meas, sc, a_group, b_group, min_a, min_b, n_perm=N_PERM):
    """One graded comparison of the scores of two groups."""
    a = [v for v in meas if v["group"] == a_group and v["vh"] in sc]
    b = [v for v in meas if v["group"] == b_group and v["vh"] in sc]
    out = {"n_" + a_group: len(a), "n_" + b_group: len(b), "auc": None, "p": None, "strata_used": 0}
    if len(a) < min_a or len(b) < min_b:
        out["verdict"] = "too few"
        return out
    out["auc"] = round(auc([sc[v["vh"]] for v in a], [sc[v["vh"]] for v in b]), 4)
    p, used = perm_test([(v["group"], v["mav"], sc[v["vh"]]) for v in a + b], a_group, n_perm)
    out["p"] = None if p is None else round(p, 5)
    out["strata_used"] = used
    if p is None:
        out["verdict"] = "too few"
    else:
        out["verdict"] = "held" if (p < ALPHA and out["auc"] >= MIN_AUC) else "failed"
    return out


def describe(meas):
    """D1: per indicator, shares above the controls' 90th percentile and AUCs (cases vs controls, cases vs pilot)."""
    out = {}
    for i in INDICATORS:
        vals = {g: [v["ind"][i] for v in meas if v["group"] == g and i in v["ind"]]
                for g in ("case", "control", "pilot")}
        d = {"n": {g: len(x) for g, x in vals.items()}}
        if len(vals["control"]) >= 10:
            thr = pctl(vals["control"])
            d["control_p90"] = round(thr, 5)
            d["above"] = {}
            for g, x in vals.items():
                k = sum(1 for y in x if y > thr)
                d["above"][g] = {"k": k, "n": len(x), "share": round(k / len(x), 4) if x else None,
                                 "wilson95": wilson(k, len(x))}
        for g in ("control", "pilot"):
            a = auc(vals["case"], vals[g])
            d["auc_case_vs_" + g] = None if a is None else round(a, 4)
        d["median"] = {g: (None if not x else round(median(x), 5)) for g, x in vals.items()}
        out[i] = d
    return out


def grade(log_rows, n_perm=N_PERM):
    veh = vehicle_values(log_rows)
    meas = [v for v in veh if v["measured"] >= 1 and v["ind"]]
    res = {"grade_p3": __version__, "n_perm": n_perm, "seed": SEED, "vehicles": {}}
    for g in ("case", "control", "pilot"):
        vs = [v for v in veh if v["group"] == g]
        ms = [v for v in meas if v["group"] == g]
        gaps = [v["nearest_gap_d"] for v in ms if v["nearest_gap_d"] is not None]
        res["vehicles"][g] = {"in_rows": len(vs), "measured": len(ms),
                              "logs": sum(v["logs"] for v in vs), "logs_measured": sum(v["measured"] for v in vs),
                              "nearest_gap_d_median": median(gaps),
                              "indicators_per_vehicle_median": median([len(v["ind"]) for v in ms])}
    sc_max = scores(meas, "max")
    sc_mean = scores(meas, "mean")
    res["P1"] = compare(meas, sc_max, "case", "control", MIN_CASES, MIN_CONTROLS, n_perm)
    res["P2"] = compare(meas, sc_max, "case", "pilot", MIN_CASES, MIN_PILOT, n_perm)
    res["D1"] = describe(meas)
    res["D1_mean_score"] = compare(meas, sc_mean, "case", "control", MIN_CASES, MIN_CONTROLS, n_perm)
    res["rule"] = ("P1 and P2 hold only if p < %.2f and AUC >= %.2f; 'too few' below %d measured cases, %d controls "
                   "(P1) or %d pilot vehicles (P2). D1 and D1_mean_score are descriptive."
                   % (ALPHA, MIN_AUC, MIN_CASES, MIN_CONTROLS, MIN_PILOT))
    return res


def vehicle_table(log_rows):
    """Per measured vehicle: hashed id, group, type, indicator medians and the score (for the published table)."""
    meas = [v for v in vehicle_values(log_rows) if v["measured"] >= 1 and v["ind"]]
    sc = scores(meas, "max")
    return [{"vh": v["vh"], "group": v["group"], "mav": v["mav"], "measured": v["measured"],
             "nearest_gap_d": v["nearest_gap_d"], "ind": {i: round(x, 5) for i, x in v["ind"].items()},
             "score": round(sc[v["vh"]], 5)} for v in meas]


def read_rows(path):
    rows = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--rows", required=True)
    ap.add_argument("--out-dir", default="/out")
    a = ap.parse_args(argv)
    os.makedirs(a.out_dir, exist_ok=True)
    rows = read_rows(a.rows)
    res = grade(rows)
    with open(os.path.join(a.out_dir, "grade_p3.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(res, f, indent=1)
        f.write("\n")
    with open(os.path.join(a.out_dir, "vehicles_p3.jsonl"), "w", encoding="utf-8", newline="\n") as f:
        for v in vehicle_table(rows):
            f.write(json.dumps(v) + "\n")
    print(json.dumps({"P1": res["P1"], "P2": res["P2"]}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
