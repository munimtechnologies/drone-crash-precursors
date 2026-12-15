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

**Status: closed on 2026-12-15 without a confirmatory test.** The public fleet is too thin: see
[RESULT-P3.md](RESULT-P3.md). Only 53 hardware/software-crash flights (31 vehicles) have at least 3 earlier flights
of the same vehicle, under the plan's own cutoff of 60. No flight log was opened and no indicator value was computed.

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

## History

- 2026-12-11: `feas_p3.py` counts, from the public index alone (one request, no flight log), how many crash logs
  have enough earlier logs of the same vehicle. Only counts are written.
- 2026-12-12: [DRAFT-PLAN-P3.md](DRAFT-PLAN-P3.md), a draft of the confirmatory plan (never frozen).
- 2026-12-12, first count ([feas/feas_p3.json](feas/feas_p3.json), 502,228 index entries, 353,426 eligible
  logs, 36,242 vehicles): the index has **no flight start time**, so the upload date is the only time basis. 246
  `crash_sw_hw` logs (188 vehicles), 81 `crash_pilot` logs (56 vehicles); only 47 crash_sw_hw logs have 3 earlier
  logs within 90 days.
- 2026-12-12: `feas_p3b.py` 0.2.0 failed on a truncated download; counted nothing.
- 2026-12-15: `feas_p3b.py` 0.2.1 (checked, retried download). Second count
  ([feas/feas_p3b.json](feas/feas_p3b.json), 502,927 entries, 36,293 vehicles, 111,886 re-uploads collapsed): 239
  crash_sw_hw flights from 188 vehicles; 53 (31 vehicles) with at least 3 earlier flights, 74 (50 vehicles) with at
  least 1 within a year. **Study closed**, see [RESULT-P3.md](RESULT-P3.md).

## Licence

Code: Apache-2.0. Text and result files: CC BY 4.0. PX4 and pyulog are BSD-3-Clause.
