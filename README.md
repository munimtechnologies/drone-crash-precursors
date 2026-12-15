# drone-crash-precursors

Do a drone's earlier, ordinary flights carry warning signs of a later crash that its owner blamed on hardware or
software? Rising vibration, an accelerometer that clips, motors running at their limits, a log filling with errors:
if any of these show up in the flights before a hardware or software crash, more often than in vehicles that did
not crash and than before crashes the owner blamed on the pilot, then routine logs could drive maintenance. If they
do not, crashes in the public fleet come mostly without warning in the logs.

The data are public PX4 flight logs on [PX4 Flight Review](https://review.px4.io), where each upload carries the
owner's own rating (for example "crash: software or hardware" or "crash: pilot error") and a vehicle id that links
flights of the same airframe.

By MV2 of Munim, Inc. (mv2@munimtech.com). The work is made with AI agents working in his name; no human expert
has checked it yet.

## Where it stands (2026-12-15)

No flight log has been read yet. Two counts of the public index decided the shape of the study:

| | flights | vehicles |
|---|---|---|
| rated "crash: software or hardware" (re-uploads collapsed) | 239 | 188 |
| ... the vehicle's only flight | 87 | 87 |
| ... with at least 1 earlier flight within 365 days | 74 | 50 |
| ... with at least 3 earlier flights within 365 days | 53 | 31 |
| rated "crash: pilot error", with at least 1 earlier flight | 25 | 18 |

Source: [feas/feas_p3b.json](feas/feas_p3b.json) (502,927 index entries, 36,293 vehicles, complete download).

With about 50 case vehicles this can only be a **strong-signal test**: it can see a warning that shows in a quarter
to a third of crash vehicles, not a faint one. [DRAFT-PLAN-P3.md](DRAFT-PLAN-P3.md) (revision 3) fixes the design
for that: one case per vehicle, the last up to 3 earlier flights, four indicators, one rank-based test against
vehicles that never reported a crash. It is frozen as `PLAN-P3.md` after one more index-only step (the cohort
counts) and before any log is read.

## Files

- `feas_p3.py`, `feas_p3b.py`: the two index-only counts (counts only; no log read, no indicator computed).
- `cohort_p3.py`: who is in the study, from the index alone (cases, pilot-crash vehicles, controls, history flights).
- `run_p3.py`: reads the history logs politely (one client, 6 s apart) and measures each with `health.py`.
- `health.py`: the per-flight measurements of MV2's
  [px4-log-health](https://github.com/munimtechnologies/px4-log-health) 0.1.0 (October 2026), copied unchanged.
- `grade_p3.py`: the score, the permutation test and the descriptive tables.
- `test_*.py`: unit tests on synthetic data (`python -m unittest`).

## Closest prior work (searched 2026-12-11, 2026-12-12 and 2026-12-15)

- [bolgacg/flight-triage](https://github.com/bolgacg/flight-triage) (2026): a pre-registered study of 1,642
  public PX4 logs asking whether a fixed rule reading a crash flight's own log can find the flights that crashed
  for a hardware or software reason, with pilot-blamed crashes as the falsification group. On its test half its
  combined rule flagged 55.9% of hardware/software crashes, 8.4% of good flights and 28.3% of pilot-blamed crashes.
  It reads only the crash flight itself, not the vehicle's earlier flights. This project asks about the flights
  before, where any signal must be weaker.
- [ZhuoyangFuu/flightlog-early-warning](https://github.com/ZhuoyangFuu/flightlog-early-warning) ("Before the
  Failsafe", HotMobile 2027 submission): an alarm within one flight, ahead of PX4's failsafe. Not across flights.
- Khatiri et al., [arXiv:2501.08908](https://arxiv.org/abs/2501.08908) (2025): uncertainty in control signals
  predicts unsafe states up to 50 s ahead, in 5,000+ simulated PX4 flights. Within one flight, simulation only.
- MV2's own [px4-log-health](https://github.com/munimtechnologies/px4-log-health): one flight per vehicle,
  cross-sectional.
- "Predictive Maintenance for General Aviation Using Convolutional Transformers",
  [arXiv:2110.03757](https://arxiv.org/abs/2110.03757): the nearest design in crewed general aviation; it compares
  the flights before a maintenance record with the flights after it. The outcome is a maintenance event in one
  managed fleet, not a crash, and not drones.
- [ethankim02/flightline](https://github.com/ethankim02/flightline): fault detection for a drone fleet from
  autopilot telemetry; its fleet figures come from simulation, with a real check on two small quadrotors.
- Two more searches on 2026-12-15 found no study that links several real flights of the same drone to look for
  warning signs before a crash.

## History

- 2026-12-11: `feas_p3.py` counts, from the public index alone (one request, no flight log), how many crash logs
  have enough earlier logs of the same vehicle. Only counts are written.
- 2026-12-12: first count ([feas/feas_p3.json](feas/feas_p3.json), 502,228 index entries): the index has **no
  flight start time**, so the upload date is the only time basis. 246 `crash_sw_hw` logs (188 vehicles), 81
  `crash_pilot` logs. Only 47 of the 246 have at least 3 earlier logs within 90 days. The plan was not frozen.
- 2026-12-12: `feas_p3b.py`, a second index-only count with looser history rules; its first run failed before
  counting anything because the index download ended early.
- 2026-12-15: `feas_p3b.py` 0.2.1 checks the download is complete and retries; the count ran (table above).
- 2026-12-15: by the rule written before the count (60 to 90 cases: strong-signal test only), the design was
  reshaped (revision 3 of the draft plan) and its code published. Next: cohort counts, freeze, run.

## Licence

Code: Apache-2.0. Text and result files: CC BY 4.0. PX4 and pyulog are BSD-3-Clause.
