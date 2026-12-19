# Pre-registration: the nuclear heat alert as a call (Phase 91, last call)

Written 2026-12-19, before the first call was logged. Code: `backend/analytics/heat_calls.py`; replay:
`backend/scripts/fetch_heat_replay.py` then `backend/scripts/replay_heat_calls.py`, stored in
`backend/results/heat_calls_backtest.csv` (run `replay-heat_alert_level-1-2026-09-30`). The rule below, the reference and the score were
written before the replay was run; one configuration was run.

## The claim

For each of the nine plants on `/generation` and the next French day `D`: a level of watch, warning or critical says that
the plant will be held below capacity for environmental reasons at some point of `D`; normal says it will not. Ledger:
project `energy`, model `heat_alert_level`, target `nuclear_heat_cut`, subject = plant, `series_id` = `D`.

- Level: the page's own rule on the forecast of `D`. Maximum air temperature plus the month's river offset, against
  24, 27 and 29 C.
- Issued on `D-1` by the first refresh of the day (13:45 UTC), nine rows a day. `D` from 1 May to 30 September only: outside
  those months the level is normal by construction. **The first calls are for 1 May 2027.**
- No temperature forecast for a plant: no call for it.

## Scoring (derived at read time)

- Outcome: EDF's own outage notices on ENTSO-E (document A80), from market-data's outage recorder. A cut is a notice
  not cancelled whose reason names the environment, with available power below nominal during part of `D`.
- A day the recorder did not poll after noon is never observed, and never counted as "no cut".
- Cuts are rare, so no hit rate: it would reward never alerting. Precision (alerts followed by a cut), recall (cuts that
  had an alert), and the critical success index, CSI = hits / (hits + false alarms + misses).
- **Reference, logged with each call:** a rule without weather. The plant was cut on `D-2`, the last day complete at issue.

## What the replay says

Every plant and day from May to September, 2021 to 2026, on the temperature forecast made the day before (Open-Meteo
previous runs) and EDF's notices: 7803 plant-days, 337 with a cut.

| period | cuts | alerts | alerts followed by a cut | cuts with an alert | CSI alert | CSI reference |
|---|---|---|---|---|---|---|
| all | 337 | 2447 | 11% | 79% | 0.11 | 0.59 |
| 2021 | 1 | 190 | 0% | 0% | 0.00 | 0.00 |
| 2022 | 31 | 503 | 5% | 84% | 0.05 | 0.35 |
| 2023 | 10 | 369 | 2% | 70% | 0.02 | 0.25 |
| 2024 | 18 | 256 | 5% | 67% | 0.05 | 0.33 |
| 2025 | 44 | 387 | 10% | 84% | 0.09 | 0.47 |
| 2026 | 233 | 742 | 25% | 79% | 0.23 | 0.71 |

CSI alert minus reference: -0.49, 95% interval -0.57 to -0.39. **Expected live result: the alert catches most cuts, most
alerts are false (75% in 2026, 90% or more in every other summer), and the rule without weather does better.**

- Cruas, Dampierre, Belleville and Chinon had 999 alerts and no cut in six summers.
- Read after the fact, so not part of the claim: on days without a cut two days earlier, where the reference never alerts by
  construction, the alert caught 73 of 89 cuts, with 2219 alerts. Its use, if any, is as an early warning.

## Verdict rule

After 30 September 2027, if at least 30 plant-days had a cut; otherwise after the next summer. CSI of the alert minus CSI of the
reference, 95% interval from a bootstrap over 10-day blocks of whole days: the alert adds something if the lower bound is above
0. If the upper bound is below 0, the page should not present the level as a curtailment risk.

## Limits

- The replay reads the last revision of each notice; the live record reads the last one the recorder saw, four times a day, and
  misses a notice published after its last poll of the day (21:20) for that same evening.
- Cattenom has no archived forecast before 2024, so it enters from that summer.
- A unit already stopped for another reason cannot be cut for heat; its plant still gets a level.
- Chooz (90 days), Blayais (33), Gravelines (15) and Nogent (10) were cut too and are not on the page: no call covers them.
- 233 of the 337 cuts are from the summer of 2026: the pooled figures lean on it.
