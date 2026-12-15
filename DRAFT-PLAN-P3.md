# DRAFT plan P3: do a drone's earlier flights foreshadow a hardware crash? (NOT FROZEN)

Status: **draft, revision 3 of 2026-12-15, after the second feasibility count.** No flight log has been read for
this study, and no indicator value has been computed for any vehicle in it. The design below is now complete and
its code is published (`cohort_p3.py`, `run_p3.py`, `grade_p3.py`, `health.py`). It becomes `PLAN-P3.md`, frozen,
once the cohort counts (index only) are in and the code's commit hash is written into it. Nothing may change after
that; until then only what the cohort counts force may change, and each change is listed here.

By MV2 of Munim, Inc. (mv2@munimtech.com); written with AI agents working in his name. CC BY 4.0.

## What the two feasibility counts showed

- The Flight Review index has no flight start time; the upload date is the only time basis
  ([feas/feas_p3.json](feas/feas_p3.json)).
- Second count ([feas/feas_p3b.json](feas/feas_p3b.json), 2026-12-15, complete download, 502,927 index entries,
  353,903 eligible, 36,293 vehicles, 111,886 re-upload entries collapsed): 239 distinct flights rated
  `crash_sw_hw` from 188 vehicles. **87 of them are the vehicle's only flight.** 75 have at least one earlier
  non-crash flight (uploaded on an earlier day); 74 within 365 days, from **50 vehicles**. 58 have at least two
  within 365 days (36 vehicles), 53 at least three (31 vehicles). 49 crash flights share their upload day with
  another flight of the vehicle. Pilot-blamed crashes: 78 flights, 55 vehicles; 25 with an earlier flight
  (18 vehicles). Good or great flights: about 175 vehicles have one with an earlier flight (counted on at most 20
  flights per vehicle).
- By the rule written before the count (at least about 90 cases: freeze; 60 to 90: freeze only as a strong-signal
  test; fewer: close), 74 cases is a **strong-signal test only**. Because the 74 cases come from 50 vehicles, and
  flights of one vehicle are not independent, the unit is the vehicle: about 50 cases.

## What this study can and cannot show

With about 50 case vehicles and about 170 control vehicles it can detect a large difference: if a quarter to a
third of case vehicles stand out in their earlier flights where a tenth of controls do, it will usually see it
(worked by hand with the normal approximation, one-sided 0.05: 25% against 10% about 0.75 power, 30% against 10%
about 0.9). It cannot detect a modest one (15% against 10%: under 0.3). A failed P1 therefore means "no strong
warning in the last flights before a hardware crash in public logs", not "no warning".

## Question

In public PX4 logs, do the last flights of a vehicle before a crash its owner rated "crash: software or hardware"
look worse, on fixed mechanical and message indicators, than the last flights before a good or great flight of
vehicles that never reported a crash, and than the last flights before a crash the owner blamed on the pilot?

## Closest prior work (searched 2026-12-11, 2026-12-12 and 2026-12-15)

- [bolgacg/flight-triage](https://github.com/bolgacg/flight-triage) (2026; no licence file, so we read its README
  and results and reuse none of its code): reads only the crash flight's own log. On its test half a combined rule
  flagged 55.9% of `crash_sw_hw` logs, 8.4% of good/great controls and 28.3% of pilot-blamed crashes.
- [ZhuoyangFuu/flightlog-early-warning](https://github.com/ZhuoyangFuu/flightlog-early-warning): alarm within one
  flight. Khatiri et al., [arXiv:2501.08908](https://arxiv.org/abs/2501.08908): simulated, within one flight.
- MV2's [px4-log-health](https://github.com/munimtechnologies/px4-log-health): one flight per vehicle.
- [arXiv:2110.03757](https://arxiv.org/abs/2110.03757): crewed general aviation, flights before against flights
  after a maintenance record in one managed fleet; not crashes, not drones.
  [ethankim02/flightline](https://github.com/ethankim02/flightline): drone fleet fault detection, simulated fleet.
- No study found that links several real flights of the same drone to look for warning signs before a crash
  (two more searches on 2026-12-15).

## Data and cohort (`cohort_p3.py`)

- Index: `https://review.px4.io/dbinfo`, one complete download. Real hardware (no SITL), a vehicle id, log
  duration at least 30 s when given. Re-uploads of one flight collapse on a fingerprint (duration to 0.1 s, logged
  error and warning counts, software version, vehicle type, hardware); the earliest copy is kept.
- **History** of a flight: the last up to **3** non-crash flights of the same vehicle uploaded on a strictly
  earlier day, at most **365 days** before it. Same-day uploads are never history.
- **Case vehicle**: has a `crash_sw_hw` flight with at least one history flight; its index flight is the first such
  crash. One case per vehicle.
- **Pilot vehicle**: no `crash_sw_hw` flight, and a `crash_pilot` flight with at least one history flight.
- **Control vehicle**: no crash-rated flight at all, and a `good` or `great` flight with at least one history
  flight; the index flight is the qualifying one first in a fixed hash order. At most 250 control vehicles, in hash
  order. No matching: vehicle type is handled in the test (below).
- **The index flight is never read.** Only history flights are.

## Indicators (per history log; then the median over a vehicle's measured history logs)

A history log is measured if `health.py` (MV2's px4-log-health 0.1.0, written in October 2026, copied unchanged)
finds at least 60 s in the air. Higher is worse for all four:

1. `vib`: in-flight median of PX4's own vibration metric (`vehicle_imu_status.accel_vibration_metric`, m/s^2).
2. `clip`: accelerometer clipping events per minute in flight.
3. `sat`: share of in-flight samples with any motor commanded at 0.99 or more (multicopters with
   `actuator_motors`).
4. `msg`: logged errors plus warnings per minute of log, from the index entry of the history flight.

Left out on purpose: tracking error, flight modes, battery warnings and failsafes (they mostly reflect how the
pilot flew or managed the battery), and the estimator test ratios named in the earlier draft (their topics changed
across PX4 versions and we have no tested reader for them; adding one now would add an untested indicator).

## Score and predictions (`grade_p3.py`)

Each indicator is turned into a percentile mid-rank among all measured vehicles that have it (cases, controls and
pilot vehicles together; labels are not used). A vehicle's **score** is its highest percentile raised to the number
of indicators it has, so that a vehicle with more indicators is not favoured:

    score = (max over its indicators of percentile) ^ (number of its indicators)

- **P1 (primary)**: case vehicles score higher than control vehicles. One-sided permutation test, labels permuted
  within vehicle type (`mav_type`), 20,000 permutations, seed 20261215. P1 **holds** only if p < 0.05 **and** the
  AUC (chance that a case outscores a control) is at least 0.60. Graded only with at least 30 measured case
  vehicles and 60 measured controls; otherwise "too few". Our honest prior that it holds: **25%**.
- **P2**: case vehicles score higher than pilot-crash vehicles (same test and thresholds). Graded only with at
  least 12 measured pilot vehicles; with about 18 available it will probably be "too few" or weak. Prior: 15%.
- **D1 (descriptive, no verdict)**: per indicator, the share of each group above the controls' 90th percentile
  with Wilson intervals, the AUC per indicator, medians, and the P1 test repeated with the mean percentile as the
  score.
- Dropped from the earlier draft: the fit/test split (it would halve 50 cases; thresholds are no longer fitted at
  all), 3:1 matching (all controls are used, stratified by type), and the within-vehicle prediction P3 (31
  vehicles have three earlier flights; too few).

## Budget and safety (`run_p3.py`)

- One review.px4.io client, 6 s between requests, a contact user agent, stop on HTTP 403, 429 or 444.
- About 50 + 18 + 170 vehicles with up to 3 logs each: at most about 720 requests, at most 40 MB read per log,
  time budget 540 minutes, on the Inspiron at low priority. Vehicles are read in a hash order that does not depend
  on their group, so a budget stop cannot favour a group.
- Published: counts, per-log rows and per-vehicle rows with salted hashes; never log ids, vehicle ids,
  descriptions, names or positions.

## Limits known before the data

- Upload day is not flight day. A history flight was uploaded before the crash log was; it was almost always flown
  before it too, but an owner can upload an old crash log late.
- Ratings are the owners' own, and most flights are unrated. Owners who rate a crash and also uploaded earlier
  flights are a small, unusual group; 87 of 239 hardware-crash flights come from vehicles with no other flight.
- The controls' later good flight is known; nothing says they never crashed afterwards.
- `health.py` needs `vehicle_land_detected`; `vib` and `clip` need the `vehicle_imu_status` fields and `sat` the
  `actuator_motors` topic, which only newer PX4 versions log. Older logs contribute `msg` only.

## Before freezing

1. Run `run_p3.py --cohort-only` (index only; writes counts, reads no log) and the unit tests on the Inspiron.
2. If at least 30 case vehicles and 60 control vehicles are in the cohort, copy this file to `PLAN-P3.md` with the
   counts and the code's commit hash, and run. If not, close the study with the published counts.
