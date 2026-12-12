# DRAFT plan P3: do a drone's earlier flights foreshadow a hardware crash? (NOT FROZEN)

Status: **draft, revised 2026-12-12 after the first feasibility count.** No flight log has been read for this study.
The plan is frozen as `PLAN-P3.md`, with its code and a commit hash, before any flight log is downloaded. Anything
in this draft may still change until then; nothing after freezing may.

By MV2 of Munim, Inc. (mv2@munimtech.com); written with AI agents working in his name. CC BY 4.0.

## Feasibility result (feas_p3.py 0.1.0, 2026-12-12; feas/feas_p3.json)

- The Flight Review index has no flight start time. The upload date is the only time basis. Bulk uploads (a whole
  history on one day) make "earlier" unknowable inside a batch.
- 246 `crash_sw_hw` logs (188 vehicles), 81 `crash_pilot` (56 vehicles), 20,503 good/great logs.
- Cases with at least 3 / 5 / 8 earlier logs within 90 / 180 / 365 days: 47 / 45 / 43 (pilot crashes 17 / 14 / 12).
  The draft's rule of thumb was about 150 cases, so the original rule cannot be frozen as written.
- Power, worked by hand (normal approximation, one-sided alpha 0.05, 3 controls per case): with 100 cases a flag
  rate of 20% against 10% is detected with power about 0.8, 25% against 10% about 0.97, 15% against 10% about 0.4;
  with 60 cases 20% against 10% falls to about 0.6. So about 90-100 cases are the least that can detect a modest
  signal; with 60 only a strong one. Below that the study could only report that it cannot tell. The second count
  (feas_p3b.py) decides between a reshaped plan and closing.

## Question

In public PX4 logs, does a vehicle's ordinary flying before a crash its owner rated "crash: software or hardware"
(`crash_sw_hw`) look different from (a) the same stretch before a good or great flight of a matched vehicle and
(b) the stretch before a crash the owner blamed on the pilot (`crash_pilot`)?

Why it matters: maintenance rules for drones (for example the maintenance objectives in SORA risk assessments) are
written by flight hours and calendar, not by what the logs say. If hardware crashes leave traces in routine logs
beforehand, log-driven maintenance could catch some of them. If not, that is worth knowing too.

## Closest prior work (searched 2026-12-11 and 2026-12-12)

- [bolgacg/flight-triage](https://github.com/bolgacg/flight-triage) (2026; no licence file, so we read its README
  and results but reuse none of its code): reads only the crash flight's own log. On its test half a combined rule
  flagged 76 of 136 `crash_sw_hw` logs (55.9%) against 32 of 379 good/great controls (8.4%) and 13 of 46
  pilot-blamed crashes (28.3%). Its numbers are the ceiling we expect to stay far below.
- [ZhuoyangFuu/flightlog-early-warning](https://github.com/ZhuoyangFuu/flightlog-early-warning): alarm within one
  flight. Khatiri et al., [arXiv:2501.08908](https://arxiv.org/abs/2501.08908): simulated, within one flight.
- MV2's [px4-log-health](https://github.com/munimtechnologies/px4-log-health): one flight per vehicle.
- No study found that links several flights of the same vehicle to look for warning signs before a crash
  (searches 2026-12-11 and 2026-12-12, three each).

## Data

- Index: `https://review.px4.io/dbinfo`, one request; public, non-CI logs; real hardware (no SITL); duration >= 30 s.
- Time basis: the **upload date** (the only one the index has). Re-uploads of one flight collapse on a fingerprint
  (duration to 0.1 s, logged error and warning counts, software version, vehicle type, hardware).
  Open option: read each index log's own start time from its file (needs the case log to be opened, so it would be
  a plan change stated before freezing).
- **Cases**: `crash_sw_hw` logs with at least H earlier non-crash flights within W days [F: set from feas_p3b].
- **Falsification group**: `crash_pilot` logs with the same history rule.
- **Controls**: `good`/`great` logs with the same history rule, matched 3:1 to cases on vehicle type (`mav_type`)
  and on the number of earlier flights (bands), in a fixed hash order; one index log per vehicle per group.
- **History logs**: the last up to 3-5 earlier flights in the window. The index log itself is never read.
- Split: sha256 of the vehicle id decides fit half / test half (a vehicle is in one half only).

## Indicators (per history log, then the median over a vehicle's history logs)

Computed by our own code from the ULog topics PX4 writes by default; thresholds set on the fit half:

1. High-frequency vibration (`sensor_combined` accelerometer, RMS of the high-passed signal in flight).
2. Accelerometer clipping per minute.
3. Estimator innovation test ratio, 95th percentile.
4. Share of in-flight time with any motor output at its limit.
5. Battery: minimum cell voltage under load and take-off sag per cell.
6. Logged errors and warnings per minute.

Excluded on purpose: tracking error and flight-mode use, which mostly reflect the pilot.

## Predictions (fixed before data; prior odds are our honest guesses)

- **P1 (primary)**: on the test half, a combined rule (any indicator beyond its fit-half control 90th percentile,
  overall false-alarm rate on fit-half controls held at <= 15%) flags case histories more often than control
  histories. One-sided Fisher exact test, alpha 0.05. Prior odds it holds: 30% (lowered from 35%: fewer cases,
  weaker history).
- **P2**: the rule flags case histories more often than pilot-crash histories (one-sided, alpha 0.05). Prior: 20%.
- **P3 (within vehicle)**: only if at least 40 cases have >= 6 earlier flights; otherwise descriptive.
- **D1 (descriptive)**: per indicator, case, control and pilot rates on the test half with Wilson intervals, and a
  lead-time table.

## Budget and safety

- One review.px4.io client, >= 6 s between requests, a contact user agent, stop on any 429 or 5xx run.
- Download budget [F]: cases x 3-5 logs, 3x controls, all pilot crashes; on the Inspiron, with a time budget below
  the unit's limit.
- Published: counts, rates, per-log indicator rows with hashed ids; never log ids, descriptions, vehicle names or
  positions.

## Before freezing

1. Read `feas_p3b.json`. If at least about 90 cases qualify (60-90: freeze only as a strong-signal test and say so) under one history rule, fix that rule, the budget and
   the code, and freeze. If fewer, close the study with the published counts (a clean "the public fleet cannot test
   this" is the result), or reshape with the open option above, stating why before freezing.
2. Write and test the cohort builder and indicator code on synthetic data, publish them, then freeze this file as
   PLAN-P3.md with the code's commit hash.
