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

## Closest prior work (searched 2026-12-11)

- [bolgacg/flight-triage](https://github.com/bolgacg/flight-triage) (2026): a pre-registered study of 1,642
  public PX4 logs asking whether a fixed rule reading a crash flight's own log can find the flights that crashed
  for a hardware or software reason, with pilot-blamed crashes as the falsification group. It reads only the
  crash flight itself, not the vehicle's earlier flights. This project asks about the flights before.
- Khatiri et al., [arXiv:2501.08908](https://arxiv.org/abs/2501.08908) (2025): uncertainty in control signals
  predicts unsafe states up to 50 s ahead, in 5,000+ simulated PX4 flights. Within one flight, simulation only.
- MV2's own [px4-log-health](https://github.com/munimtechnologies/px4-log-health): one flight per vehicle,
  cross-sectional.

## Status

- 2026-12-11: `feas_p3.py` counts, from the public index alone (one request, no flight log), how many crash logs
  have enough earlier logs of the same vehicle, on the upload date and on the flight's own start time, against
  pilot-blamed crashes and good flights. Only counts are written. The confirmatory plan will be written from
  these counts and frozen before any flight log is read.

## Licence

Code: Apache-2.0. Text and result files: CC BY 4.0. PX4 and pyulog are BSD-3-Clause.
