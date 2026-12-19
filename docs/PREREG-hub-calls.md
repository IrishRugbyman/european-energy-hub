# Pre-registration: the hub's fair-value reading as a call (Phase 91, call 1 of 4)

Written 2026-12-19, before the outcome of any call was public and before the first call that counts.
Code: `backend/analytics/hub_calls.py`; replay: `backend/scripts/replay_hub_calls.py`, stored in
`backend/results/hub_calls_backtest.csv` (run `replay-368a82b2b0-2026-12-18`).

## The claim

`/spreads` reads each fundamental zone (DE-LU, FR, NL, IT-NORD, BE) as RICH (z >= 0.5), CHEAP (z <= -0.5)
or FAIR. Read as a call: after RICH the day-ahead base price falls, after CHEAP it rises. No size and no
position: the day-ahead index cannot be held across delivery days.

- `t`: the zone's reading date, its last trading day with every input.
- `T`: the first delivery day whose auction result is not public at issue (the result for `X` is public from
  13:00 Berlin on `X-1`). At the 13:45 and 20:15 UTC refreshes that is `D+2`.
- Target: the sign of `base(T) - base(t)`, `base` as in `power_daily`.
- `t+1` is not the target: its result is public before a refresh can issue the call. The one-day proxy
  Sharpe on `/spreads` is therefore not what this record is held to.
- **Weekday targets only.** The model is fitted on trading days and weekends clear far lower whatever the
  reading says.
- One call per (zone, `T`), by the first refresh that has a reading for it. FAIR is logged as no call.

## Scoring (derived at read time; the ledger stores the outcome only)

- Hit: the price moved the called way. A flat day is a miss.
- **Reference, logged with each call:** a rule with no model. Price above its own mean over the last 30
  weekdays falls, below it rises. Same days, same outcome.
- By chance: how often the price moved the called way over all settled rows of the zone, FAIR included.
- Gain: the move in the called direction, EUR/MWh, median shown.

## What the replay says

The live rule on history: model refitted on each past day on the data up to it, one call per weekday target,
2025-02 to 2026-12. Middle case, a reading at least three days old (mean lag 3.6 days). By chance: 50%.

| zone | calls | reading | no-model rule |
|---|---|---|---|
| DE-LU | 309 | 50% | 68% |
| FR | 325 | 61% | 66% |
| NL | 295 | 58% | 67% |
| IT-NORD | 344 | 65% | 61% |
| BE | 280 | 63% | 65% |

The reading is a coin flip in DE-LU, and the no-model rule does better in four zones of five. Readings two or
four days old give the same picture. **Expected live result: the reading beats chance outside DE-LU and does
not beat the reference.**

## Verdict rule

None before 60 target days. The five zones move together, so the unit is the target day, not the call. Then,
with 95% intervals from a bootstrap over target days, all zones pooled:

1. hit rate minus chance: above 0 means the reading has information;
2. hit rate minus the reference: above 0 means the fair-value model adds something. If it is not, the reading
   should not be presented on `/spreads` as a signal, whatever (1) says.

## Deviations and limits

- **Five rows do not count** (ledger ids 98920 to 98924, issued 2026-12-19 00:23 UTC for Sunday 2026-12-20).
  They were logged before the weekday rule was added, and the ledger cannot drop them. The rule was set the
  same night, before the auction result for that day. They carry no reference call either.
- The first replay of that night scored trading-day targets only and gave 53% to 67%. It is superseded: it
  left out the weekends that the live calls would have hit and had no reference.
- The replay uses today's data vintage. Its consecutive calls overlap, so the effective sample is smaller than
  the count.
- Wind and solar forecasts reach the snapshot one to three days later for NL, BE, IT-NORD and FR than for
  DE-LU, which makes those readings older.
