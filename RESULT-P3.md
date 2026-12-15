# Result: the public fleet cannot test this (study closed 2026-12-15)

Question: do a drone's earlier, ordinary flights carry warning signs of a later crash that the owner blamed on
hardware or software (`crash_sw_hw` in PX4 Flight Review)?

Made with AI agents working in MV2's name (MV2 of Munim, Inc., mv2@munimtech.com); no human expert has checked it.
No flight log was opened and no indicator value was computed. Only index counts were made, so nothing about
outcomes was seen before this decision.

## Counts (feas_p3b 0.2.1, complete download of 34,468,711 bytes, 502,927 index entries, 36,293 vehicles)

After collapsing 111,886 re-uploads of the same flight, there are 239 hardware/software-crash flights from 188
vehicles (78 pilot-blamed crashes from 55 vehicles).

| History rule (earlier flights of the same vehicle) | crash_sw_hw cases (vehicles) | crash_pilot cases (vehicles) |
|---|---|---|
| >= 1 within 365 days | 74 (50) | 25 (18) |
| >= 1 at any time | 75 (51) | 25 (18) |
| >= 2 within 365 days | 58 (36) | 21 (16) |
| >= 3 within 90 days | 47 (27) | 17 (13) |
| >= 5 within 180 days | 45 (25) | 14 (11) |
| >= 3 within 365 days | 53 (31) | 19 (14) |
| >= 3 at any time | 53 (31) | 19 (14) |

87 of the 239 hardware crashes are the only flight of their vehicle in the index, and 49 have another upload on the
same day (order unknown: the index has no flight start time).

## Decision

The draft plan's rule was: freeze if at least about 90 cases remain under one history rule; 60-90 only as a
strong-signal test; below 60 close. The rules with at least 3 earlier flights (the minimum for a history to show
a trend) leave 53 cases from 31 vehicles (up to 6 cases per vehicle), under 60. The only rules above 60 (74-75
cases, 50 vehicles) use a single earlier flight, which is a one-point comparison and not a change over time, and
the pilot-crash comparison group would have 25 cases. A study with that power could only detect an
implausibly large effect, so it would most likely return "no signal" for reasons of sample size. We therefore
**close the study without a confirmatory test.** Honest result: the public Flight Review fleet is too thin
to test whether hardware crashes can be seen coming in a vehicle's earlier routine logs.

## What would reopen it

- A data source with flight start times and per-vehicle histories (the index has only the upload date).
- Reading each log's own start time to order flights within same-day batches (could add some cases; the
  total number of vehicles with hardware crashes and several earlier flights stays about 30-50).
- A larger rated set (more owners rating crashes).

Code: `feas_p3.py`, `feas_p3b.py` (Apache-2.0). Counts: `feas/feas_p3.json`, `feas/feas_p3b.json` (CC BY 4.0).
