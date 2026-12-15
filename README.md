# drone-crash-precursors

Do a drone's earlier, ordinary flights carry warning signs of a later crash that its owner blamed on hardware or
software? Rising vibration, motors running at their limits, a battery that sags more each week, an estimator that
struggles: if any of these show up flights or weeks before a hardware or software crash, more often than in
vehicles that did not crash and than before crashes the owner blamed on the pilot, then routine logs could drive
maintenance. If they do not, crashes in the public fleet come mostly without warning in the logs.

The data are public PX4 flight logs on [PX4 Flight Review](https://review.px4.io), where each upload carries the
owner's own rating (for example "crash: software or hardware" or "crash: pilot error") and a vehicle id that links
flights of the same airframe.

By MV2 of Munim, Inc. (mv2@munimtech.com). The work is made with AI agents working in his name; no human expert
has checked it yet.

## Closest prior work (searched 2026-12-11 and 2026-12-12)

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

## Status

- 2026-12-11: `feas_p3.py` counts, from the public index alone (one request, no flight log), how many crash logs
  have enough earlier logs of the same vehicle. Only counts are written.
- 2026-12-12: [DRAFT-PLAN-P3.md](DRAFT-PLAN-P3.md), a draft of the confirmatory plan (not frozen).
- 2026-12-12, **feasibility result** ([feas/feas_p3.json](feas/feas_p3.json), 502,228 index entries, 353,426
  eligible real-flight logs from 36,242 vehicles): the index has **no flight start time** (`start_time_utc` and
  `vehicle_flight_time` are absent), so the upload date is the only time basis, and bulk uploads blur it. There are
  246 `crash_sw_hw` logs (188 vehicles) and 81 `crash_pilot` logs (56 vehicles). Only 47 of the 246 have at least
  3 earlier logs of the same vehicle within 90 days (45 for 5 in 180 days, 43 for 8 in 365 days; for pilot crashes
  17, 14 and 12). That is below the roughly 150 cases the draft asked for, so **the plan is not frozen**.
- 2026-12-12: `feas_p3b.py` (a second index-only count, counts only, no indicator value is computed) tests looser
  history rules (at least 1, 2 or 3 earlier flights within 365 or 730 days or at any time), collapses re-uploads of
  one flight, and counts crash logs uploaded in a same-day batch. The plan is frozen only if enough cases remain
  for a usable test, or the study closes with these counts.
- 2026-12-12: the first run of `feas_p3b.py` 0.2.0 failed before counting anything: the index download ended early
  ("Compressed file ended before the end-of-stream marker was reached"). No count was produced, so nothing was seen.
- 2026-12-15: `feas_p3b.py` 0.2.1 downloads the index to a temporary file, checks it is complete (Content-Length and
  a full gzip decode), and tries again up to three more times, 30, 60 and 120 s apart. The counting code is unchanged;
  new tests cover truncated bodies, network errors and giving up. The result file now records each download try.

## Licence

Code: Apache-2.0. Text and result files: CC BY 4.0. PX4 and pyulog are BSD-3-Clause.
