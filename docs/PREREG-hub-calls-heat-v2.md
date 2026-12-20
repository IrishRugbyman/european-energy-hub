# Pre-registration: the nuclear heat alert as a call, version 2

Written 2026-12-20, before any heat call was logged. Replaces `docs/PREREG-hub-calls-heat.md`, whose version 1 never issued one.
Code: `backend/analytics/heat_calls.py`; replay: `backend/scripts/fetch_heat_replay.py` then
`backend/scripts/replay_heat_calls.py`, stored in `backend/results/heat_calls_backtest.csv` (run
`replay-heat_alert_level-2-2026-09-30`).

## What changes from version 1

Only the plants. The level, the issue time, the season, the outcome, the reference, the scores and the interval are the same.

- Out: Cruas, Dampierre, Belleville, Chinon. 999 alerts and no cut in the summers of 2021 to 2026.
- In: Blayais, Nogent, Chooz, Gravelines, which EDF cut for environmental reasons in those summers.
- **The list was chosen on the same summers as the replay below**, so the replay flatters any plant-days score against version 1. It is
  not evidence that the alert got better. Only the summers to come are.

## The claim

For each of the nine plants on `/generation` (Tricastin, Saint-Alban, Bugey, Golfech, Blayais, Nogent, Chooz, Cattenom,
Gravelines) and the next French day `D`: a level of watch, warning or critical says that the plant will be held below capacity for
environmental reasons at some point of `D`; normal says it will not. Ledger: project `energy`, model `heat_alert_level`
version 2, target `nuclear_heat_cut`, subject = plant, `series_id` = `D`.

- Level: the page's own rule on the forecast of `D`. Maximum air temperature plus the month's river offset, against
  24, 27 and 29 C. The offset was measured on the Rhone and is applied everywhere.
- Issued on `D-1` by the first refresh of the day (13:45 UTC), nine rows a day, `D` from 1 May to 30 September only.
  **The first calls are for 1 May 2027.**
- No temperature forecast for a plant: no call for it.

## Scoring (derived at read time)

- Outcome: EDF's own outage notices on ENTSO-E (document A80), from market-data's outage recorder. A cut is a notice
  not cancelled whose reason names the environment, with available power below nominal during part of `D`.
- A day the recorder did not poll after noon is never observed, and never counted as "no cut".
- Precision (alerts followed by a cut), recall (cuts that had an alert), CSI = hits / (hits + false alarms + misses).
- **Reference, logged with each call:** a rule without weather. The plant was cut on `D-2`, the last day complete at issue.

## What the replay says

May to September, 2021 to 2026, on the temperature forecast made the day before: 7344 plant-days, 485 with a cut.

| period | cuts | alerts | alerts followed by a cut | cuts with an alert | CSI alert | CSI reference |
|---|---|---|---|---|---|---|
| all | 485 | 1912 | 17% | 66% | 0.15 | 0.63 |
| 2021 | 1 | 138 | 0% | 0% | 0.00 | 0.00 |
| 2022 | 33 | 382 | 7% | 79% | 0.07 | 0.32 |
| 2023 | 10 | 271 | 3% | 70% | 0.03 | 0.25 |
| 2024 | 18 | 196 | 6% | 67% | 0.06 | 0.33 |
| 2025 | 55 | 310 | 13% | 73% | 0.12 | 0.43 |
| 2026 | 368 | 615 | 38% | 64% | 0.31 | 0.74 |

CSI alert minus reference: -0.47, 95% interval -0.56 to -0.39. **Expected live result: most alerts are false, about two cuts in
three have one, and the rule without weather does better.**

- The two plants where a Rhone offset has least reason to hold do worst on recall: Chooz 26 of 90 cut days, Gravelines (sea) 2 of 15.
- Read after the fact, so not part of the claim: on days without a cut two days earlier the alert caught 86 of 114 cuts,
  with 1637 alerts.

## Verdict rule

After 30 September 2027, if at least 30 plant-days had a cut; otherwise after the next summer. CSI of the alert minus CSI of the
reference, 95% interval from a bootstrap over 10-day blocks of whole days: the alert adds something if the lower bound is above
0. If the upper bound is below 0, the page should not present the level as a curtailment risk.

## Limits

- The replay reads the last revision of each notice; the live record reads the last one the recorder saw, four times a day, and
  misses a notice published after its last poll of the day (21:20) for that same evening.
- Chooz and Cattenom have no archived forecast before 2024, so they enter from that summer.
- A unit already stopped for another reason cannot be cut for heat; its plant still gets a level.
- 368 of the 485 cuts are from the summer of 2026: the pooled figures lean on it.
- A plant not on the list that is cut for the first time is shown by `/generation` from EDF's notice, and is not scored.
