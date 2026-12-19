# Pre-registration: the imbalance direction as a call (Phase 91, call 2 of 4)

Written 2026-12-19, before the first call was logged. Code: `backend/analytics/imbalance_calls.py`; replay:
`backend/scripts/replay_imbalance_calls.py`, stored in `backend/results/imbalance_calls_backtest.csv` (run
`replay-tc_ols_asof-1-2026-11-30`). The rule was fixed before the replay was read; one configuration was run.

## The claim

For the next Berlin day `D`: the mean reBAP of `D` is above or below the mean of the five days before it, with a
probability. Ledger: project `energy`, model `tc_ols_asof`, target `rebap_excess_sign`, subject `DE`, `series_id` = `D`.

- Issued on `D-1` by the first refresh that has every input, in practice the 20:15 UTC one. One call per day,
  weekends included.
- Model: that of the `/imbalance` page (`imbalance.models.tc_ols`, OLS on three features, last 252 days), with
  each input as old as it is at that hour: wind forecast of `D`, NRV-Saldo of `D-2`, reBAP of `D-21`. Only days up
  to `D-21` are fitted on.
- An input that is missing or incomplete: no call that day.

The page's own signal uses the reBAP and the NRV-Saldo of `D-1`. A day's reBAP is published 11 to 20 days later, so
that signal describes past days and could not have been issued. Its 65.6% is not what this record is held to.

## Scoring (derived at read time)

- The outcome settles when `D` and the five days before it are all published, so two to three weeks later. A day
  still unpublished after 60 days expires.
- Hit: the reBAP landed on the called side. Brier score of the probability.
- **Reference, logged with each call:** the share of days above trend on the same weekday, in the same fit window.

## What the replay says

Every day from 2022-07-07 to 2026-11-30 with its inputs. Brier: lower is better.

| period | days | model | weekday rule | Brier model | Brier weekday |
|---|---|---|---|---|---|
| all | 1602 | 59.6% | 62.7% | 0.237 | 0.232 |
| 2022 (from July) | 178 | 61.8% | 55.1% | 0.234 | 0.263 |
| 2023 | 364 | 56.0% | 62.1% | 0.247 | 0.235 |
| 2024 | 365 | 54.5% | 65.8% | 0.249 | 0.225 |
| 2025 | 364 | 62.1% | 61.8% | 0.235 | 0.226 |
| 2026 (to November) | 331 | 65.0% | 65.0% | 0.217 | 0.225 |

Model minus weekday rule: -3.1 points, 95% interval -6.8 to +0.6 (20-day blocks). **Expected live result: better than
a coin, not better than the weekday.** The forecast desk reached the same answer with a 09:30 issue and shelved the
target (58.3% against 63.1%).

## Verdict rule

At 250 scored days, with a paired bootstrap over 20-day blocks: the model adds something if the lower bound of hit rate
minus the weekday rule's is above 0, or that of the weekday Brier minus the model's. Otherwise it does not. 250 days can only
show a gap of about 9 points, so the replay stays the stronger evidence unless the live record departs from it.

## Limits

- The replay uses the forecasts and reBAP as stored today, not the first published version.
- Complete wind forecasts have been stored the evening before only since 2026-12-12. Before that the replay assumes
  they were available then; they were published at that time but not collected.
- The forecast desk's target of the same kind is cut on the UTC day, this one on the Berlin day: the two are not the same series.
