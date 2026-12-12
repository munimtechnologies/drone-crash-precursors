# DRAFT plan P3: do a drone's earlier flights foreshadow a hardware crash? (NOT FROZEN)

Status: **draft, 2026-12-12.** No flight log has been read for this study. The numbers marked [F] are set from
the index-only feasibility count (`feas_p3.py`, job `crash-precursor-feas-v1`, still queued on 2026-12-12) and
the plan is frozen as `PLAN-P3.md`, with its code and a commit hash, before any flight log is downloaded. Anything
in this draft may still change until then; nothing after freezing may.

By MV2 of Munim, Inc. (mv2@munimtech.com); written with AI agents working in his name. CC BY 4.0.

## Question

In public PX4 logs, does a vehicle's ordinary flying in the weeks **before** a crash its owner rated
"crash: software or hardware" (`crash_sw_hw`) look different from (a) the same stretch before a good or great
flight of a matched vehicle and (b) the stretch before a crash the owner blamed on the pilot (`crash_pilot`)?

Why it matters: maintenance rules for drones (for example the maintenance objectives in SORA risk assessments) are
written by flight hours and calendar, not by what the logs say. If hardware crashes leave traces in routine logs
beforehand, log-driven maintenance could catch some of them. If not, that is worth knowing too: the public fleet's
hardware crashes would then come without warning in the signals PX4 already records.

## Closest prior work (searched 2026-12-11 and 2026-12-12)

- [bolgacg/flight-triage](https://github.com/bolgacg/flight-triage) (Bolgac Gulen, 2026; no licence file, so we
  read its README and results but reuse none of its code): a pre-registered study that reads only the crash
  flight's own log. On its test half a combined rule flagged 76 of 136 `crash_sw_hw` logs (55.9%) against 32 of
  379 good/great controls (8.4%) and 13 of 46 pilot-blamed crashes (28.3%) (`data/results.json`, read
  2026-12-12). Its strongest single indicators on the crash flight were tracking error, high-frequency vibration
  and estimator innovation measures. It does not look at a vehicle's earlier flights. Its numbers are the ceiling
  we expect to stay far below: signs in earlier flights must be weaker than in the crash flight itself.
- [ZhuoyangFuu/flightlog-early-warning](https://github.com/ZhuoyangFuu/flightlog-early-warning) ("Before the
  Failsafe", Fu and Shi, HotMobile 2027 submission): learns an alarm within one flight, ahead of PX4's failsafe,
  from Flight Review logs. Within a flight, seconds ahead; not across flights.
- Khatiri et al., [arXiv:2501.08908](https://arxiv.org/abs/2501.08908): unsafe states predicted up to 50 s ahead
  in simulated PX4 flights.
- MV2's [px4-log-health](https://github.com/munimtechnologies/px4-log-health): one flight per vehicle.
- No study found that links several flights of the same vehicle to look for warning signs before a crash.

## Data

- Index: `https://review.px4.io/dbinfo`, one request, at the start of the run; public, non-CI logs; real hardware
  (no SITL); duration >= 30 s.
- Time basis [F]: the flight's own start time where the feasibility count shows it is present for most logs,
  otherwise the upload date. Re-uploads collapse on equal `vehicle_flight_time`.
- **Cases**: `crash_sw_hw` logs with >= 3 earlier non-crash logs of the same vehicle within W days [F: 90 or 180].
- **Falsification group**: `crash_pilot` logs with the same history rule.
- **Controls**: `good`/`great` logs with the same history rule, matched 3:1 to cases on vehicle type
  (`mav_type`) and on the number of earlier logs in the window (1-2 bands), drawn in a fixed hash order; a vehicle
  gives at most one index log per group.
- **History logs**: for each index log, its last H earlier non-crash logs in the window (H = 3, or up to 5 when
  present). The index log itself is never read: the study is about the flights before.
- Split: sha256 of the vehicle id decides fit half / test half (a vehicle is in one half only).

## Indicators (per history log, then the median over a vehicle's history logs)

All computed by our own code from the ULog topics PX4 writes by default, with thresholds set on the fit half:

1. High-frequency vibration: `sensor_combined` accelerometer, RMS of the high-passed signal in flight.
2. Accelerometer clipping per minute (`sensor_accel` / `vehicle_imu_status` clip counters).
3. Estimator innovation test ratio, 95th percentile (`estimator_status` / `estimator_innovation_test_ratios`).
4. Share of in-flight time with any motor output at its limit (`actuator_outputs` / `actuator_motors`).
5. Battery: minimum cell voltage under load and the take-off sag per cell (`battery_status`).
6. Logged errors and warnings per minute (`logging` messages, level <= warning), counted by level.

Excluded on purpose: tracking error and flight-mode use, which mostly reflect the pilot.

## Predictions (fixed before data; prior odds are our honest guesses)

- **P1 (primary)**: on the test half, a combined rule (any indicator beyond its fit-half control 90th
  percentile, with the overall false-alarm rate on fit-half controls held at <= 15%) flags case histories more
  often than control histories. One-sided Fisher exact test, alpha 0.05. Prior odds it holds: 35%.
- **P2**: the rule flags case histories more often than pilot-crash histories (one-sided, alpha 0.05). If P1 holds
  and P2 does not, the signal is "vehicles that crash", not "hardware about to fail". Prior: 25%.
- **P3 (within vehicle)**: for cases with >= 6 earlier logs, the change from the earliest 3 to the last 3 is
  larger (in the bad direction) than for controls, per indicator, sign test on matched pairs. Descriptive if
  fewer than 40 such cases [F].
- **D1 (descriptive)**: per indicator, case, control and pilot rates on the test half with Wilson intervals, and
  a lead-time table (the history log's days before the index log).

## Budget and safety

- One review.px4.io client, >= 6 s between requests, a contact user agent, stop on any 429 or 5xx run.
- Download budget [F]: about 150 cases x 3-5 logs, 3x controls, all pilot crashes; about 2,500-3,500 logs, on the
  Inspiron (long, network-bound), with a time budget below the unit's limit.
- Published: counts, rates, per-log indicator rows with hashed ids; never log ids, descriptions, vehicle names or
  positions.

## Before freezing

1. Read `feas_p3.json`; fix W, the time basis and the budget; if fewer than about 150 cases qualify on any basis,
   do not freeze: report the counts and close or reshape the question.
2. Write and test the cohort builder and indicator code on synthetic data, publish them, then freeze this file
   as PLAN-P3.md with the code's commit hash.
