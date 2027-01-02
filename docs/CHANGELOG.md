# Energy Hub Changelog

## 2027-01-02 - Wind and solar missing for more than three days are missing, not 0

- ENTSO-E has published no German wind or solar since 27 December 2026, 19:00. The rule of 29 December (below) called a hole unknown for three
  days, then 0 MW: Germany read 19% renewable and 522 gCO2/kWh on 1 January. Its last complete day is 27 December: 75% and 134.
- A whole zone's wind and sun do not stop for days: their holes now stay unknown until the next row, whatever their length. The other fuels
  keep the three days (a plant can be off). Wind gone for days also counts when it had rows in only half the hours before. Exception by name:
  Kosovo, which stopped reporting wind for good on 28 March 2023 (`_STOPPED_REPORTING`).
- The hourly table read 17 days, so the hole would have filled it around 13 January and turned back into zeros: a zone with an open gap is now
  read from a week before its last known day.
- EU sums: the 48-hour stack sizes a zone on its history and not on the same 10 days, so it cannot show Europe without German wind; once the
  hole fills those 10 days (6 January) it is hidden until Germany is back. The EU capacity factors leave out the capacity of an unknown fuel,
  and the panel of capacity factors by zone carries its date. Carbon intensity and renewable share of Europe end on 27 December.
- The "older data" notice counts days with a known total only, so Germany is named there once it is more than 7 days late.
- Checked on all zones since 2021: 338 daily values and 1,000 quarter-hours go from a number to unknown, none to another number. Besides
  Germany: Ireland, North Macedonia, Serbia, Kosovo (wind), Switzerland, Estonia (solar). On /spreads one thing moves, the hindsight
  comparison for DE-LU: Sharpe with realised weather 2.20 (was 2.04) nonlinear, 2.82 (was 2.64) linear, its premium 1.17 (was 1.01).

## 2027-01-02 - The German imbalance price, half an hour old (Phase 94)

- `/imbalance` opens with "Price now, estimated": the four TSOs' own estimate of the reBAP, out about 20 minutes after each quarter-hour, with
  its time and age, the day so far and a chart of yesterday and today. The settled price is 33 days behind at the moment (the source still
  marks all of December "N.A.").
- The days without a settled price are a dashed amber line on the daily chart, in a column of their own: the two are never one line.
- The gap to the settled price is on the page, per year and on the dearest 1% of quarter-hours. In 2026 half the estimates were within
  0.7 EUR/MWh, 3.5 on average, 28.9 on the dearest 1%; the worst was off by 3,200. Table and method: market-data `docs/CHANGELOG.md`.
- Freshness: the refresh runs twice a day, too slow for this. The market-data recorder rewrites a small file every 15 minutes and
  `/api/imbalance/estimate` reads it (`IMBALANCE_ESTIMATE_FILE` overrides the path); the API still never reads PostgreSQL. The page asks again
  every 5 minutes, says so when the newest estimate is over two hours old, and shows the settled prices whatever happens to the estimate.
- Tables `imbalance_estimate_gap` and `imbalance_estimate_daily`, `analytics/imbalance_estimate.py`; 2 seconds of the refresh.
- The 10-day chart of settled prices read its UTC times in the visitor's own time zone; it is on German time now.
- Open: the source states no licence, and its legal notice asks for written consent before the site's contents are reproduced. This holds
  for the settled reBAP and the NRV-Saldo already shown here too.
- To watch: 7 December 2026 is estimated at 1,499 EUR/MWh on average, 14 quarter-hours above 3,000, in a real shortage (the grid 1.5 GW short
  on the operational balance). Not confirmed until that day is settled.

## 2027-01-02 - The desk's price forecasts against outside models

- `/track-record` has a card "Against outside models": the desk's live German price forecasts next to those of some 40 public models that
  EnergyBench (energybench.live, data CC BY 4.0) runs every day at 11:30, before the same auction. Live forecasts only, on the days both
  sides forecast, in mean absolute error of the hourly price. Table `track_record_yardstick`, `analytics/track_record_yardstick.py`,
  `/api/track-record/yardstick`; the refresh fetches the day's file first (`energybench`, about 9 seconds).
- First reading, 15 shared days from 14 December: the headline blend is at 20.6 EUR/MWh, ahead of 24 of 36 models and behind the strongest
  (`timeh2o_cov`, 13.8, closer on 11 of 15 days). Too few days for a test, which starts at 20 and is adjusted for the number of models (Holm).
- EnergyBench's own scores are not used. Its German "actual" differs from the auction price on 16 of 94 days, by 4 to 42 EUR/MWh on average;
  ours equals SMARD's on all 94. On the two such days checked (19 and 28 December) its series is the EXAA 10:15 auction, to the cent.
- Not on the page: the desk's stored backtest against their live forecasts puts the newer blends ahead of every model. That flatters the
  desk, whose models were chosen knowing those days.

## 2027-01-02 - Gas storage rule, forecasts a day earlier, lighter landing page

- `/gas` stated a rule that no longer exists: 90% by 1 November, with steps in August, September and October. Since Regulation (EU)
  2025/1733 the 90% counts on any one day from 1 October to 1 December, each country may deviate by 10 points or more, and the steps are
  indicative and set per country. The page says so, the steps are gone (`next_interim_*` left the API), and it shows how the last window went.
  A store that reached 90% and then drew down in October is no longer "Behind". The pace still aims at 1 November, now named as what it is:
  the usual peak (between 9 October and 13 November every year from 2016 to 2026).
- Ukraine is out of the "EU" storage total (reverses the decision of 2026-06-24). Its stores are the largest of all and mostly empty, and
  the EU rule does not bind it: with it the best day of 2026 read 66.7% instead of 75.0%, and 2022 to 2024 read 80 to 86%, a missed target,
  when the EU had reached 95 to 99%. On 31 December the EU fill goes from 48.3% to 54.4%, and from 12.9 to 17.3 points below the 5-year
  average. Everything built on the total follows (pace, analogs, comparison with the US, the brief). Ukraine keeps its own colour and panel.
- Britain was on the gas map at 91% full, its level of 30 December 2020, the day it left AGSI. `storage_latest` now leaves out a country
  silent for more than 14 days: it is grey, "no data", and its storage sites too. Its history stays in `storage_history`.
- Wind and solar forecasts of NL, BE, FR and IT-NORD, and the IT-NORD load forecast, are now fetched by the refresh itself (`INGEST_ARGS`).
  The nightly ingest stops before today's delivery, so their `/spreads` readings were a trading day behind DE-LU's, more around weekends.
  About 80 seconds more per refresh in the second ENTSO-E lane. From the refresh of 2 January, 13:45 UTC, the calls of these zones use the
  fresher day; the rule in `docs/PREREG-hub-calls.md` (last trading day with every input) is the same, its remark on late forecasts is not.
- Two traps that the earlier forecasts would have sprung. French, Belgian and Dutch nuclear read 0 GW on a day after the last published
  output: the last reading is now carried, for 14 days at most, then the day is left out. And a day with only part of a zone's technologies
  counted the others as 0 MW: on 1 and 2 January ENTSO-E had Germany's offshore wind alone. Such a day is now left out until it is whole.
  In the history that drops 481 zone-days of 134,040, one of them German (2026-09-08); no kept value changed.
- The landing page no longer loads recharts or leaflet (154 kB compressed): each page is its own chunk, and the library groups in
  `vite.config.ts` are ordered so that react and clsx stay out of them. A tab left open across a deploy reloads once by itself.

## 2027-01-01 - Daily brief (Phase 92)

- New page `/brief`, first in the header, and its text on the landing page: what moved since the day before, the most unusual moves first.
  Day-ahead power in 18 markets, clean spark spreads, border flows, TTF, carbon and EU gas storage, then the site's own calls and their
  last 30 days. Endpoint `/api/brief`, table `daily_brief`, built by `analytics/brief.py` as the last pass of the refresh.
- "Unusual" is the distance from the usual change of the same series, same weekday for power: a rise into a Saturday ranks above a larger
  fall. The page shows it as a count ("more unusual than 50 of 51"). A market without the new day is named, never filled with its old price.
- TTF and carbon are dated to the day they traded: `prices_daily` carries the last price forward, which reads as "unchanged".
- `analytics/brief_writer.py` can have Claude Haiku 5.5 word the chosen facts. The code checks the text against the facts it cites: numbers,
  signs, dates, weekdays, places and directions, and no cause, superlative, relative day or number in words. A refused text is sent back once,
  then the template is shown. Called once per refresh, never by a visitor. Without a key (`backend/.env.refresh`) there is no call.
- Not decided yet: Haiku, Sonnet or the template. `scripts/replay_brief.py` compares them on past days and needs the key.
- No wind or generation facts: `market_data` holds no German wind or solar after 27 December 17:45 UTC, and the site shows them as 0.
- Found on the way: on 1 January `/generation` showed installed wind falling to 0.0 GW in 2027, from Corsica alone. The newest year now waits
  until the zones that reported hold 95% of the capacity of the year before. Two tests that fail on 1 January are fixed with it.
- The header shows its links in full from 1280 px instead of 1024: with one more, "Tools" slid under the search box.

## 2026-12-31 - Forecasts issued on the load backup say so

- ENTSO-E left out the German load forecast for 1 January, and the desk's blends were lost. The desk now has a backup (forecast-desk CHANGELOG);
  a forecast that used it says so under its chart on `/track-record`. New field `load_source` in `/api/track-record/latest`.

## 2026-12-30 - The desk's stronger blends are on the track record

- `/track-record` (German power price) now lists `blend_nbt_hb`, `blend_pfc_hb`, `blend_pfs_hb` and `blend_pfd_hb`: names, descriptions,
  colours, live scores, backtest, and a live comparison with the headline. Issued every morning since 18 to 21 December, they were
  scored but shown nowhere. The latest forecast draws the headline, the two strongest challengers and the baseline; the rest
  stay behind the button.
- Backtest CRPS against the headline: -8%, -15%, -17% (596 days) and -23% (586 days).
- "Built with PriorLabs-TabPFN" stands under the page's title: the licence asks for it wherever those forecasts are shown.

## 2026-12-29 - Solar on a day published only until the evening

- In zones that report solar at night too, a day with missing hours kept the average of the hours it had: DE-LU showed 2.8 GW for
  27 December, published until 18:45, where the day comes to 2.2 GW.
- Each such day is now judged by which hours are missing. Dark ones count as zero. If the sun was up in them (they held more than 2% of
  the 24 hours before), solar is unknown for that day, and so are the total and the renewable share.
- Solar is judged day by day: a day published until dark is known even when the next one is still empty.

## 2026-12-29 - The refresh fetches and builds in parallel

- It took 17 to 27 min a run (23 to 28 December): 24 sources fetched one after another, then a 4 to 5 min rebuild. The sources now
  run in four lanes at the same time (`INGEST_LANES`): gas storage, ENTSO-E in two, everything else. No ENTSO-E request was refused
  with 16 at once instead of 8.
- The track record (91 s) and the generation tables (69 s) are built in processes of their own while the rest runs.
- Measured on 29 December: fetching 5 min 48 s against 15 min 55 s for the refresh of the same day (hydro has since moved to the shorter ENTSO-E lane, not timed); the build steps 98 s, at a peak
  of 3.0 GB (2.2 GB before, the unit's cap is 4 GB). Same row counts as the live snapshot in the tables built in parallel.

## 2026-12-29 - Daily solar averages count the night

- Daily means were taken over the stored rows, and many zones have no solar row at night: solar was 1.3 to 2 times too high in
  most zones (not in DE-LU, Spain, Sweden, Finland). `_whole_day_mean` counts the absent slots as zero, unless they are a gap.
- Last 12 months, previously -> now: solar FR 6298 -> 4093 MW, IT-NORD 2740 -> 1498, PL 4508 -> 2615; renewable share FR 29.0 ->
  26.3%, BE 50.6 -> 44.4%, IT-NORD 36.9 -> 31.1%, IT-CNOR 37.2 -> 27.7%, PL 35.0 -> 28.8%, GR 63.1 -> 57.1%.
- Sum of the zones in 2025: solar 44.5 -> 34.5 GW, all fuels 355.6 -> 345.3 GW. All years since 2021 change alike, with the capacity
  factors, carbon intensity, price correlations and merit-order bins built on them. DE-LU does not change.
- Check: realised solar as a share of load is now near the day-ahead forecast's (FR 9.3 -> 5.9%, forecast 4.9%; BE 16.9 -> 10.3%,
  forecast 8.4%; DE-LU 12.6%, forecast 12.5%).
- `generation_forecast_daily` takes its realised shares from the same table. The published signals use the forecast and do not move; the
  look-ahead comparison does (premium in Sharpe: FR -0.61 -> -0.84, IT-NORD -0.02 -> 0.26, others within 0.04).
- Not changed: the 90-day solar forecast error on /generation is still averaged over the hours with a stored row.

## 2026-12-29 - Generation not published yet is no longer shown as 0 MW

- German wind fell from 38 GW to 0 at 19:00 on 27 Dec and solar was 0 all day: the hours were not published yet. market-data's
  fetcher stores no zeros, so an absent row is either a real zero or a gap, and `_pivot_and_merge_wind` made both 0.
- An absent value is now unknown when the fuel was running just before (at least 25% of its last week's mean), or for solar when the
  gap covers midday, for gaps up to 3 days in a fuel above 1% of the zone's output. Otherwise it is 0. On 26-27 Dec this agrees with
  the zeros and blanks ENTSO-E sends for NL, GR and IE-SEM.
- A total or renewable share with an unknown fuel is unknown. `generation_latest` is the last complete day (DE-LU: 26 Dec, 66%
  renewable, where 27 Dec read 74% without its solar). No published value changed; 241 of 102,199 zone-days lose their total.
- Sums over Europe leave out an hour or day when the zones not fully published usually make over 2% of the total.
- The zone panel shows the last complete day and names the fuels still to come; a stack with an unknown fuel breaks instead of dropping.
- Known limit: Portugal's wind on 28 April 2025 (the blackout) counts as unknown, not zero.

## 2026-12-28 - /power: the map hour by hour, a new layout, zones compared

- Time bar under the price map: play a day, drag to an hour, step through the last 8 delivery days. New endpoint
  `/api/power/hourly-map` (all zones on one gap-free UTC hour axis, 62 KB).
- Price colours are eight classes with an equal share of that day's zone-hours, fixed while the hours play, dark to bright. The old fixed
  scale put most of Europe in one or two colours. Prices below zero have their own colour. The value is printed on each zone.
- Zone, compared zone, metric, day and hour are in the address, so a view can be shared; Back closes a zone.
- One control bar and one line of facts replace the floating boxes. Border gaps, the widest gap and both tables follow the hour.
- Zone panel in tabs (Price, History, Generation). It opens on the day by hour against the day before and the 90-day average, or against
  another zone. DE-LU also shows the forecast desk's 80% range, issued before the auction.
- A zone needs 75% of a day's hours for a day average. Great Britain's index is only known after delivery: its last full day is
  shown with an asterisk and its date.
- Fixed on the way: border labels had no width, weekday bars were black, the price calendar ran out of the panel.
- The hourly test fixture put every hour at midnight (`date` + hours); it now has real hours.

## 2026-12-28 - /power: hours, dates, colours and borders that were wrong

- Hourly prices sat on the wrong hour, by an amount that depended on the visitor: the API's zone-less UTC timestamps were read as
  local time. `lib/deliveryTime.ts` reads them as UTC and groups on the CET delivery day. DE-LU's 86 EUR peak of 29 Dec is at 18:00
  everywhere; it was at 17:00 in a UTC browser and 16:00 in Paris.
- "Top congestion" only compared zones of one country, some of which share no border. It is now the widest gap among the followed
  borders (`lib/borders.ts`), and opens that border.
- The strip shows the day of the data on the map, not always the price day. "Last 48h" is now the last two delivery days, and
  "Generation mix - today", empty whenever the source ran a day late, is the last day published.
- Cheaper than usual is green in the zone panel too (`priceDeltaColor`).
- Switching between NTC and Spread did not recolour the lines.
- The side panel sits beside the map instead of over its buttons, and the zone table shows its RE% column.
- Luxembourg and Northern Ireland are filled: `frontend/scripts/extend_bidding_zones.py` adds them to DE-LU and IE-SEM.

## 2026-12-28 - Browsers ask for a new version of the page at every visit

- After a deploy, a browser that had visited before kept showing the old site: nginx sent the page with no `Cache-Control`, so the
  browser guessed how long to keep it. `nginx-energy.conf` now sends `no-cache` for pages, as freight does; `/assets/` stays cached.

## 2026-12-28 - /track-record: an unknown tab name no longer shows an empty page

- `?desk=nonsense` selected no tab. The router keeps the raw value of a key that `validateSearch` leaves out, so `deskSearch`
  (`lib/trackRecord.ts`) now returns `desk: undefined` explicitly and the price tab opens.

## 2026-12-24 - /track-record: what the reserve battery earns when it is called

- A card under the reserve strategies: profit from aFRR energy on top of `forecast_stack`, live, by backtest year and over the last 90 days,
  with calls, refilling and wear apart, and the margin asked for the next day.
- Table `track_record_reserve_energy`, field `energy` of `/api/track-record/battery-reserve`.

## 2026-12-24 - /track-record: the reserve battery that bids on a price forecast

- `forecast_stack` beside the other two reserve strategies: scores, running gain, logged days, and its plan by block above that of `stack`.
- Scores are on the days settled for all four strategies; the day count of the first verdict stays on its own three.

## 2026-12-24 - /track-record: the paper battery on the reserve auctions

- Under the paper battery: `stack` and `fcr_all` beside the day-ahead battery, compared on the days settled for all three. The morning's
  plan by block, live and backtest money, running gain, logged days.
- `analytics/track_record_reserve.py` (two tables), `/api/track-record/battery-reserve`, `lib/reserveRecord.ts`.

## 2026-12-24 - /track-record: paper battery tab

- `?desk=battery`: the forecast desk's paper battery on the German day-ahead auction. The day's bids, profit per strategy, gain over
  the 7-day average, logged days, and the backtest in its own columns and chart. Days without bids are counted up to the last refresh.
- `analytics/track_record_battery.py` (three tables), `/api/track-record/battery`, `lib/batteryRecord.ts`. A failed build shows on the
  page and does not stop the refresh.

## 2026-12-23 - The refresh fetches everything again, and says when a source keeps failing

- Every run used the full 45-minute fetch budget: border capacities were cut and scheduled flows skipped. market-data now asks
  ENTSO-E for eight series at a time. Generation, hydro, capacities and scheduled flows took 9.6 minutes together on 2026-12-23
  (generation alone took 20), so the fetch phase should end after about 20 minutes. The budget stays as a safety limit.
- A source that fails or is skipped on four runs in a row, or a quarter of them at once, now fails the unit after the rebuild, which
  sends the alert email. Before, it was only a warning in the journal.

## 2026-12-23 - One price call per zone and day, whatever the hour of the refresh

- A refresh between midnight and 13:00 Berlin would have logged the price calls of the next day a second time: the ledger's key
  holds the horizon, which goes from D+2 to D+1 at midnight. `hub_calls.issue_calls` now skips a zone and day that already has a
  call. The timer runs at 13:45 and 20:15 UTC, so it never hit this. The imbalance and heat calls always target the next day and
  are not affected.
- The storage norm of the entry below was put in the live snapshot by rebuilding its table alone, for that reason.

## 2026-12-23 - Visible bugs and API protection

- `/gas`: the storage pace card has a winter mode (November to March): net flow against the 5-year average for the date, no verdict
  or projection towards the 1 November target. In winter it used to compare a net rate with a gross injection norm and show a line
  running to an empty store. The norm (`storage_injection_seasonal`) is now net of withdrawal: EU on 21 December -4366 GWh/d,
  previously +609. It changes at the first refresh after this version. The card no longer covers the zoom buttons.
- `/gas` country panel: "Working gas 0 TWh" was the capacity divided by 1000 once too often. Germany now reads "Capacity 247 TWh".
- `/spreads`: the browser still used a gas emission factor of 0.364 where the backend has used 0.371 since 2026-12-11, so one page
  gave two clean spark spreads (6.6 and 6.0). Now one module, `lib/spreadCosts.ts`, tested against a served row. A panel whose
  request fails says so; it used to disappear or keep only its title.
- `/track-record`: opens on the headline blend, not the naive baseline, with three buttons and a list instead of about 40 buttons.
  Trial models the page does not describe are left out, and the ledger says how many.
- `/generation`: in season, a failed temperature fetch reads "No reading"; it used to read "Normal".
- `/gas` and `/power` on a phone: the top strip and the buttons no longer overlap; the map metric on `/power` is a list.
- Rate limit enforced (`app/ratelimit.py`): 300 requests a minute per visitor on `/api`, 60 on `/api/pricing`. The slowapi decorators
  never took effect: 140 requests in a row all passed. `slowapi` is replaced by `limits`.
- `db.query` retries only a locked file and raises any real error. It used to retry everything for 2.6 s and answer 200 with no rows.
  A bad `date` now gets a 422. Cached results are dropped when a new snapshot arrives.
- Crack auto-calibration works again (it imported a project archived on 2026-12-10), and a failure no longer sends its traceback.
- `maplibre-gl` 4.7 to 5.24.2, plus `seroval` and `es-toolkit`: `npm audit --omit=dev` went from two critical advisories and one high to none.

## 2026-12-20 - The nuclear heat panel shows EDF's cuts first

- `/generation`: the panel opens with the reactors EDF holds below capacity for environmental reasons, in force or announced for
  the next seven days, from its own ENTSO-E notices (`analytics/heat_cuts.py`, table `nuclear_heat_cuts`). All French nuclear
  plants, all year: Chooz, Cattenom and Saint-Alban were also cut in October 2026, when the temperature alert is off. If the outage
  recorder has not answered for 12 hours, the page says so instead of "no cut".
- The badge on the landing page and on `/power` now appears only for an EDF cut. It used to show the gigawatts at plants with a
  warning or critical level, while a critical day was followed by a cut 18% of the time. `capacity_critical_mw` and
  `capacity_warning_mw` are gone from `/api/generation/heat-risk`.
- Temperature alert: Cruas, Dampierre, Belleville and Chinon out (999 alerts, no cut in six summers), Blayais, Nogent, Chooz and
  Gravelines in. Each plant shows how its alert did in past summers; from October to April it reads "Off until May". Capacities are
  now the units' nominal power from EDF's notices (Saint-Alban 2.7 GW, not 1.5; Bugey 3.6, not 1.9; Golfech 2.6, not 1.4).
- Heat call version 2 for the new list, `docs/PREREG-hub-calls-heat-v2.md`; version 1 never issued a call. Replay: 7344 plant-days,
  485 with a cut, 17% of alerts followed by a cut (was 11%), 66% of cuts with an alert (was 79%), CSI 0.15 against 0.63 for "cut two
  days earlier", difference -0.47 [-0.56, -0.39]. The list was chosen on the same summers, so the gain in precision is no evidence.
- **The alert does not work at Gravelines (2 of 15 cut days) and is weak at Chooz (26 of 90)**: the air-to-water link was measured on
  the Rhone.

## 2026-12-19 - Phase 91, last call: the nuclear heat alert goes on the ledger

- From May to September the first refresh of the day logs, for each of the nine plants of the `/generation` heat panel, whether
  tomorrow's level is above normal (`analytics/heat_calls.py`). It settles the next day on EDF's own outage notices, read
  from market-data's outage recorder: a cut is a notice whose reason names the environment. Third section of the "Hub calls" tab,
  endpoint `/api/track-record/heat-calls`. Claim and verdict rule: `docs/PREREG-hub-calls-heat.md`. First calls: 1 May 2027.
- The level had only been calibrated on river temperature, never compared with actual cuts. ENTSO-E still serves the notices of
  past summers with their reason, so 2021 to 2026 could be replayed on the forecast made the day before.
- **Finding: most alerts are false.** 7803 plant-days, 337 with a cut: 11% of alerts were followed by a cut, 79% of cuts had an
  alert. The rule "the plant was cut two days earlier" gets 75% and 74%. CSI 0.11 against 0.59, difference -0.49
  [-0.57, -0.39]. Even `critical` was followed by a cut on 18% of days only.
- Cruas, Dampierre, Belleville and Chinon had 999 alerts and no cut in six summers. Chooz (90 cut days), Blayais (33),
  Gravelines (15) and Nogent (10) are not on the panel.
- Read after the fact: the alert did precede 73 of the 89 cuts that came without one two days earlier, at 2219 alerts.
- The 337 were recounted with separate code, same days. 233 are from 2026, the hottest of the six summers at these plants.
- The replay inputs are downloaded by `scripts/fetch_heat_replay.py` (about 30 minutes) and kept out of `market_data`: the
  recorder's table must hold only what was seen live.

## 2026-12-19 - Phase 91: p2_d1 checked and dropped, a price rule beats it

- Question: can the `p2-imbalance` p2_d1 model (is the hour's reBAP above its trailing 168 h median) go on the ledger?
  **Inputs: yes.** The DE-LU wind, solar and load forecasts of D are stored by 17:30 UTC on D-1 every evening since
  2026-12-11, and no feature reads the reBAP.
- Re-scored by live rules, one configuration fixed before the scores were read: features, target and LightGBM settings of
  `p2_d1.json`, refit on the 1st of each month on the 730 days ending 21 days earlier (reBAP lag), 2024-01 to 2026-11.
  Price rule: the hour's day-ahead price is above its own trailing 168 h median. It is public by the afternoon of D-1.

| hit rate | model | hour of the week | price rule |
|---|---|---|---|
| 2024 | 59.6% | 56.2% | 62.9% |
| 2025 | 65.4% | 59.4% | 70.4% |
| 2026 (to November) | 71.1% | 64.5% | 77.2% |
| all | 65.1% | 59.9% | 69.9% |

- The edge over the calendar is real, also on 2025-04 to 2026-11, which p2-imbalance had never scored (AUC 0.762 against
  0.674 for the hour of the week, +0.088 [+0.070, +0.104]). The price rule is better still: model minus price rule -4.8
  points [-5.7, -3.7], AUC 0.713 against 0.772. The reBAP largely follows the day-ahead price.
- **Decision: no call.** 25,000 hours already give the answer. The price rule was chosen after the model's scores were
  seen; it is the only one tried. Model and price rule are compared on the 25,341 hours with a price, the hour of the week
  on all 25,485. Forecasts are as stored today, not as first published. One-off script, not kept.

## 2026-12-19 - Phase 91, call 2 of 4: the next-day imbalance direction goes on the ledger

- The evening refresh logs whether the reBAP of tomorrow will average above or below its last five days, with a probability
  (`analytics/imbalance_calls.py`), settles it once published, and builds the `imbalance_calls_*` tables. Second section
  of the "Hub calls" tab, endpoint `/api/track-record/imbalance-calls`. Claim and verdict rule:
  `docs/PREREG-hub-calls-imbalance.md`.
- The `/imbalance` signal could not be logged as it is: it reads the reBAP and the NRV-Saldo of D-1, and a day of reBAP is
  published 11 to 20 days later. The call uses the same model with the reBAP of D-21 and the NRV of D-2.
- **Finding: the model does not beat the weekday.** 1602 days from 2022-07 to 2026-11: 59.6% against 62.7% for the weekday
  alone, difference -3.1 points [-6.8, +0.6], Brier 0.237 against 0.232. The page shows 65.6% against 64.0% on inputs that were not
  published. The forecast desk had found the same with a 09:30 issue and shelved the target.
- The model equals `imbalance.models.tc_ols` to the last digit at lag 1 (459 days). A test caught a call settling while one of
  the five earlier days was still unpublished; fixed before any row was logged.

## 2026-12-19 - Phase 91, call 1 of 4: the fair-value reading goes on the ledger

- Each refresh logs the `/spreads` reading of the five zones to `forecast_ledger` as a call (RICH: the price
  falls, CHEAP: it rises), settles the calls whose target day is priced, and builds the `hub_calls_*` tables
  (`analytics/hub_calls.py`, third pass of `refresh.py`). New tab "Hub calls" on `/track-record`, endpoint
  `/api/track-record/hub-calls`. Claim, scoring and verdict rule: `docs/PREREG-hub-calls.md`.
- The target is the first delivery day still unpublished at issue, D+2 at both refreshes. The next day, which
  the proxy backtests on `/spreads` score, is already public by then.
- **Finding: the reading does not beat a rule with no model.** On history, by the live rule (309 calls in DE-LU,
  280 to 344 elsewhere), it hits 50% in DE-LU, 61% FR, 58% NL, 65% IT-NORD, 63% BE. "Price above its own
  30-weekday mean falls" hits 68%, 66%, 67%, 61%, 65% on the same calls. That reference is logged with every
  call, so the live record shows both.
- Mistake on the way: the first version also called weekends, which clear far lower whatever the reading says,
  and its replay left them out (53% to 67%, superseded). It logged five rows for Sunday 2026-12-20. The ledger
  cannot drop them; they are listed as not counted. The weekday rule was set before that day's auction.

## 2026-12-17 - Phase 90: pages warn on the age of the data, not of the refresh

- The stale warning looked at when the refresh last ran. On 2026-12-17 that was five hours earlier, while the
  TTF curve stood at 2026-12-11 and half the zones' generation at 2026-12-13: no page said so.
- `analytics/freshness.py` records the newest date of every source behind each page (table `data_freshness`)
  with the age it normally stays within; `/api/meta` returns the age as of now. Series the price table carries
  forward (TTF, EUA, coal, NBP, Henry Hub) are dated from `market_data`, since the snapshot's last row is always
  today. A source is judged on the date half its zones have reached; zones that stop earlier are named apart.
- `StaleBanner` uses it on all pages with data, now also `/generation`, `/us-gas` and `/us-power`. `/prices` and
  `/spreads` list the last real value of each source; the TTF curve shows its settlement day.
- `/imbalance` and the landing card showed the last settled reBAP day, 11 to 20 days back, as "current" and
  "today". They carry its date. 2026-11-26, 4 priced quarter-hours of 96 on 12-14, is complete: published late.
- Refresh order: ENTSO-E has answered 599 since 2026-12-07 and its steps stood in the middle of the list, so on
  most runs from 12-10 the fetch budget ran out on them and everything after was skipped, generation included.
  ENTSO-E is now last, and within it generation goes before the border fetchers the nightly ingest also runs.
- `/power`: the EU conditions strip, the wind/solar map colours and the zone ranking took the newest day any zone
  had. When only Corsica had it, "EU wind" was Corsica's 30 MW (0%, 0 GW installed). They now use the newest day
  with 90% of the installed wind and solar (2026-12-16: 38.4%, 205 GW), the strip carries its date, and the date
  box shows the day most zones are on.
- Corsica had no data after 2026-12-13 20:30: EDF repeated one quarter-hour and the fetcher logged the refused
  write as a warning. Fixed in market-data within EDF's 14-day window, no quarter-hour lost.
- `/spreads` holding period: Sharpes for k > 1 are marked daily on k staggered sub-books (da-fair-value). On one
  snapshot, net Sharpe at k = 10, previously -> now: DE-LU 2.57 -> 1.08, FR 5.96 -> 2.25, NL 3.86 -> 1.55,
  IT-NORD 6.16 -> 2.18, BE 4.42 -> 1.45. k = 1 is unchanged and is the best row for FR, NL and BE. The warning
  on the page is gone.
- README: portfolio and reBAP headline numbers are written by `backend/scripts/update_readme.py` from the API.
  Previously -> now: portfolio Sharpe 3.80 -> 3.85, DE-LU alone 1.28 -> 1.17, reBAP signal 4.38 -> 4.43.

## 2026-12-15 - /us-gas: the season widget knows it is winter

- The "injection pace" widget aimed at 1 November in every month. In December it showed a 332-day horizon,
  a target from next autumn and status "Unknown". It now follows EIA's seasons (injection April to
  October, withdrawal November to March) and ends at 31 October or 31 March.
- The projection was the latest weekly change times the weeks left, so one cold or mild week was carried
  through a whole season. It is now today's level plus the 5-year average change for each week left, the
  usual end-of-season estimate. Week ending 2026-12-04: 2,030 Bcf at the end of March if the winter is
  average, against a 5-year average of 1,814. The end figure is the season's last weekly report, the
  chart's last point; a year with an ISO week 53 reads week 52.
- Logic moved to `analytics/us_gas.pace_stats` with tests (it had none). The widget and the map legend
  share one column, so they no longer overlap on a short window.
- `test_spreads_regime_conditional_pnl` asserted a positive Sharpe on fixture data dated from today; on
  2026-12-15 it was 0.0. It now checks the value is finite.
- Roadmap Phase 90/91 reduced to what is left: the reBAP hole is backfilled and its ~2 week lag measured
  (14 days), `/api/spreads/signal-posture` is served frozen (0.05 s), and the ledger exists.

## 2026-12-14 - /track-record: tail scores, live evidence value, challenger

- "Price spikes" (the 5% dearest hours, picked by the outcome) is gone. Scarcity replaces it: price above
  1.5 x the gas SRMC known at the issue (TTF and EUA closes of D-2). For the headline blend, 716 -> 748 hours.
  The SRMC equals the desk's own on all 798 backtest days.
- Backtest table: two tail scores over every hour (threshold-weighted CRPS), above the scarcity cut and below
  zero. A delivery day without an SRMC leaves scarcity empty, never averaged over fewer days.
- New table `track_record_evidence`: an e-value on the daily live CRPS, which may be read every day (20 is
  evidence at 5%). Headline against naive 1.32 after 2 days, challenger against headline 1.26 after 1; equal
  to `desk live-compare`.
- `blend_wx2_hb` (challenger) is listed; its seven components have names in the ledger instead of raw codes.
- Two descriptions leaned on the old hour selection and are corrected:
  - LightGBM against the calendar weather model: previously "all of it on price spikes (-16%) and
    negative-price hours (-26%)", now scarcity -5% (p = 0.46) and below zero -16% (p = 0.06). Its overall
    p-value, previously 0.016 (no lags), is now 0.045 (7 lags, as in the desk's gate).
  - Headline blend: previously "the gain is on ordinary and negative-price hours", now on ordinary prices
    only (scarcity -1.0%, p = 0.52; below zero -0.3%, p = 0.94).

## 2026-12-14 - /track-record: the German tab counted forecasts as days

- The header said "25 days scored". That was 25 forecasts, one per model and day; the correct value is 3
  delivery days. `/api/track-record/summary` now returns `n_days_scored` and the label reads it.

## 2026-12-14 - /track-record: US gas storage beside the German power price

- Two tabs. `?desk=gas` opens the forecast desk's weekly forecast of EIA's storage change: latest forecast
  by region beside three simple rules, forecast against report over 104 weeks, scores live next to the
  backtest, backtest by year. The power price tab is unchanged.
- `analytics/track_record_gas.py` (tables `track_record_gas_weeks`, `track_record_gas_scores`),
  `GET /api/track-record/gas-storage`. Built apart from the power tables: if one fails the other stays.
- Live rows start on 2026-12-16; until then the tab says so and shows the backtest, labelled.
- The analyst survey used in research is not shown: those figures are private.

## 2026-12-13 - /prices: US gas storage totals were doubled

- `us_storage_latest` and `us_storage_history` hold the five EIA regions and EIA's US-48 total.
  `/api/prices/us-gas-storage` summed all six rows, since phase 75. Week ending 2026-12-04, previously
  -> now: total 7,622 -> 3,811 Bcf, 5-year average 7,195.7 -> 3,597.7, 5-year range 6,596-7,915 ->
  3,325-3,937, surplus 426 -> 213 Bcf. The 2-year chart is halved too. The percentage against
  the average was right (5.92 -> 5.93).
- Totals and history now read the US-48 row. Summing the five regions would still give a wrong range
  (3,271-3,978), because the regions do not hit their extremes in the same year.
- `regions` holds the five regions only; US-48 is the table's total line, with a new top-level
  `implied_fill_pct`. Dates are served as YYYY-MM-DD.
- The page said EU storage was "-10.9pp below" its average, hardcoded in June. It now reads the
  latest EU figure (new fields `eu_vs_avg5_pp`, `eu_gas_day`; -16.6pp on 2026-12-11), and the sentence
  on US-to-Europe flow shows only when the EU is short and the US long (`lib/usStorage.ts`). The survey
  is Form EIA-912, not EIA-914. A shortfall now reads "deficit".
- The endpoint's test accepted a 503, which is all it ever got: the fixture had no `us_storage_*`
  tables. They are seeded now, and four of the five new tests fail on the old code.
- Old entries reconciled: phase 75's 5,670 vs 5,426 Bcf is twice the real 2,835 vs 2,713. Phase 28's
  US-48 of 3,595 is the sum of the regions it quotes, of which 189 and 1,183 match no stored series.
  Phase 29's 2,759 is right.

## 2026-12-13 - /us-gas: three storage regions had each other's names, states regrouped as EIA does

- EIA's codes are R33 South Central, R34 Mountain, R35 Pacific (`ir.eia.gov/ngs/wngsr.json`). The app
  had R33 as Mountain, R34 as Pacific and R35 as South Central, since phase 28. The stored stocks were
  right. Week ending 2026-12-04, previously -> now: South Central 297 -> 1,269 Bcf, Mountain 1,269 ->
  256, Pacific 256 -> 297. East, Midwest and the US-48 pace panel do not move.
- The map also had 14 states in the wrong region: AL, MS and KS belong to South Central; IL, IN, KY,
  MI, MN, MO, TN and WI to Midwest (they were in East); ND, NE and SD to Mountain. Rebuilt from EIA's
  list (`ir.eia.gov/ngs/notes.html`). Alaska and Hawaii are no longer drawn: the report covers the
  lower 48.
- One map of codes to names, `SERIES_REGION` in `analytics/us_gas.py`; `build_us_gas_regions.py`
  imports it, and now stops if a state has no geometry. Each GeoJSON region lists its `states`.
  `tests/test_us_gas.py` pins names and states to EIA's.
- /prices: the sentence on "Mountain and South Central regions (Gulf Coast production basins)"
  leading on pace and price sensitivity had no analysis behind it and is gone.
- The phase 28 entry (2026-Q2 log) quotes Mountain 1,053, Pacific 189, South Central 1,183 and US-48
  3,595 for 2026-06-12. The database has South Central 1,053, Mountain 226, Pacific 309, US-48 2,759.

## 2026-12-13 - /track-record: corrected weather input, figures moved

- Reference backtest is now run forecast-desk-0.1.0-8481a1e72390-2026-12-13, with each hour reading its
  own sunshine (it read the hour before). A dated correction note is in "How this record is made".
- Previously -> now, CRPS: blend 11.50 -> 11.41 (best component 11.62 -> 11.54), gbm_wx_q_cal_xs
  11.45 -> 11.34, gbm_wx_q_cal 11.48 -> 11.38, gbm_wx 12.66 -> 12.71, fund_wx_dt 13.36 -> 13.24, fund_wx
  13.47 -> 13.36. Model texts updated with them. Cause and tables: forecast-desk CHANGELOG.
- Snapshot rebuilt, site built, checked live in a browser at desktop and phone width.

## 2026-12-12 - /spreads: retracted drought rule removed, signal no longer worded as a trade

- "Today's Signal Posture" is now "Today's Fair-Value Reading": RICH / CHEAP (MILD from |z| 0.5,
  STRONG from 1.0) or FAIR. The switch to TREND below 8% wind is gone. Phase 47 had retracted it
  and Phase 64 brought it back, citing a "Phase 56 walk-forward" that is not in this log. On today's refit
  the momentum override has a lower low-wind Sharpe than the plain fade in all five zones (DE-LU
  -1.22 vs 1.32, FR 3.94 vs 6.76, NL -0.56 vs 1.96, IT-NORD -0.57 vs 1.46, BE -0.02 vs 2.83).
  IT-NORD, at 0.1% wind, goes from TREND to FAIR; the other four keep the same side and strength.
- `/api/spreads/signal-posture`: `posture`, `posture_detail`, `is_drought`, `best_k`,
  `best_sharpe_net`, `n_fade`, `n_trend`, `n_neutral` replaced by `reading`, `reading_detail`,
  `n_rich`, `n_cheap`, `n_fair`. The "zones aligned" note now needs four zones on the same side;
  it used to add up fades in opposite directions.
- A note above the three tabs that report a Sharpe says they are signal tests: the day-ahead
  index cannot be held from one delivery day to the next. "Tradeable Sharpe" is now "proxy
  Sharpe", and the "capturable alpha" claims are gone. README carries the same note and what no
  longer holds on the current window (linear ahead in 4 of 5 zones, r with wind -0.55, was +0.88).
- Holding-period table: the Sharpes for k > 1 annualise overlapping k-day returns as if the days
  were independent. Marked daily (k staggered sub-books): FR k=10 6.16 -> 2.28, IT-NORD k=10
  6.02 -> 2.11, BE k=10 4.38 -> 1.44, NL k=10 3.82 -> 1.53, DE-LU k=5 3.41 -> 1.87; k=1 is then the
  best row for FR, NL and BE. The page says so; the table itself is not recomputed yet (ROADMAP
  Phase 90).
- Checks: 22 model tables compared on one snapshot, only `frozen_signal_posture` differs; backend
  343 tests, frontend 207; replayed on the live site at desktop and phone width.

## 2026-12-12 - /track-record: the blend is the headline model

- `blend_wx_hb` added (backtest now, live rows from the 2026-12-13 issue) and labelled headline;
  `fund_wx_dt_cal` and `gbm_wx_cal` are no longer "backtest only", they are issued as its
  components. Reference backtest: run forecast-desk-0.1.0-9e3b7251aa27-2026-12-12.
- `/api/track-record/explain` and `/importance` default to the blend, then to `gbm_wx_q_cal` until
  the first blend row reaches a refresh. `explain` returns `blend`: each component's weight at the
  median per hour, null for a single model or when the weights do not cover every hour.
- The "Why this forecast" card shows those weights for the chosen hour or the day's mean. Checked in
  a browser with a replayed forecast fed to the page only.

## 2026-12-12 - /track-record: the wider-tail version of the headline model

`gbm_wx_q_cal_xs` added (backtest now, live rows from the 2026-12-13 issue); `gbm_wx_q_cal` stays
the headline. Reference backtest moved to run forecast-desk-0.1.0-4947793bb894-2026-12-12, same
scores for the models it shared with the previous run. Snapshot rebuilt, checked in a browser.

## 2026-12-12 - /track-record: why this forecast

- Waterfall of one issued forecast (gas cost and markup, then one step per input family, then the
  calibration), per day and per hour, and the average size of each family over the stored
  backtest by day subset. Tables `track_record_explain` and `track_record_importance`, endpoints
  `/api/track-record/explain` and `/api/track-record/importance`; explanations are read from the
  forecast desk's rows, never recomputed. A row whose parts do not rebuild the median is dropped
  with a warning.
- Until the first explained issue (2026-12-12) reaches a refresh, the waterfall shows its empty
  state. Checked in a browser with a replayed forecast fed to the page only.

## 2026-12-11 - daily peak is the exchange Peak product (quant-lib `peak_mask`)

`power_daily.peak_eur` averaged local 08:00-20:00 on every day, weekends included, which is no
traded product. It now uses `quant_lib.features.power_sessions.peak_mask`: Mon-Fri 08:00-20:00
local for SDAC zones (holidays stay peak, EEX convention), 07:00-19:00 London on English working
days for GB. Weekends have no peak (NULL) and their off-peak is all 24 hours. Two-year means,
previously -> now (peak / off-peak, days with a peak): DE-LU 101.41 / 116.79 (761) -> 114.60 /
111.67 (545); FR 76.50 / 92.11 (766) -> 86.51 / 87.68 (548); GB 116.32 / 113.47 (765) -> 125.67 /
111.84 (531). Weekend middays, cheap on solar, had dragged the old peak below off-peak.
`/api/spreads/peak-offpeak-trend` is now weekdays only: DE-LU 2026-12 spread 106.90 -> 132.80,
2026-10 4.34 -> 9.42; FR 2026-10 -3.47 -> 2.12. Tests: a Saturday has no peak; an English bank
holiday is off-peak for GB and peak for DE-LU (both fail on the old code).

## 2026-12-11 - gas factor against TTF is GCV-matched (quant-lib preset)

`PRESET_MARKET_DATA` gas factor 0.178 -> 0.181764 t/MWh_th (TTF is a gross quote; see
`quant-lib/docs/CHANGELOG.md`). Rebuilt on a scratch copy of `energy_hub.duckdb` (spreads tables
+ the frozen pass), previously -> now: DE-LU last CSS (2026-12-11) -10.17 -> -10.74, FSS -52.36
-> -52.92, mean CSS 2025+ -13.585 -> -14.117. Of the 23 frozen tables 22 are identical to 1e-9
(da-fair-value portfolio OOS Sharpe 3.782 and DE-LU 1.288, signal snapshot, reBAP signal): the
fair-value stack does not use CSS. `frozen_regime_conditional_pnl` moves (current FSS, portfolio
coal Sharpe 3.90 -> 3.89, transition 2.56 -> 2.81, n 60 -> 55 as 5 days re-label). Test
fixtures (`conftest.py`, `test_wave2_power.py`) use the new factor. The live DB and API still
serve the previous values until the next `refresh.py` run.

## Archives

- [2026-Q2](changelog/2026-Q2.md) - 108 entries, 2026-06-12 to 2026-06-28

## 2026-12-11 - /track-record: the forecast desk's live record

New page `/track-record` (Tools) and `/api/track-record/{summary,days,latest}`. Not live until
`refresh.py` has run once with the new code and the API is restarted (deploy order below).

- **Build.** `analytics/track_record.py` reads `forecast_ledger` (project `forecast-desk`, via
  `load_scored` / `pending`) and the latest `forecast_backtest` run (`load_backtest`) and writes
  `track_record_ledger` (every ledger row with status, JSON quantiles, derived scores),
  `track_record_live` (per model: days scored, CRPS, pinball, MAE, bias, coverage, and the
  Diebold-Mariano comparison with `naive_d1` from 20 paired days), `track_record_daily` (per-day
  CRPS difference for the cumulative chart) and `track_record_backtest` (overall and per year,
  with run id and code hash). Scores are derived from `(prediction, outcome)`, never read from
  the ledger. A failed build leaves empty tables and `meta.track_record_build_error`.
- **Check.** On the real data the backtest rows reproduce the desk's own `results/backtest_summary.csv`
  for `fund_d1fc` (CRPS 13.88, pinball 6.68, DM -22.4). The live ledger holds no desk row today
  (`select ... from forecast_ledger where project='forecast-desk'` is empty), so the page opens in
  its empty state: backtest reference table and methods, live columns "--".
- **Tests.** `tests/test_track_record.py` (18, seeded fixture + empty state + unknown model),
  `src/lib/trackRecord.test.ts` (16).

## 2026-12-11 - Wave 3: dated frozen outputs instead of per-request refits

The `/spreads` fair-value stack and the reBAP signal no longer fit on request. The refresh
fits them once on the snapshot it just built and stores each endpoint's payload in a
`frozen_*` table; the API replays it with `as_of` and `built_at`. Not in the served snapshot
until the next `refresh.py` run and an API restart (deploy order in the Wave 3 report).

- **Models.** `analytics/fundamental.py` moved verbatim to the new repo
  `~/quant/power/da-fair-value` (`da_fair_value.fundamental`); `analytics/sharpe_payload.py`
  went with it. `compute_rebap_signal` became `analytics.imbalance.build_rebap_signal`, built on
  `imbalance.models.tc_ols` (`~/quant/power-balancing/imbalance`).
- **Build.** `analytics/frozen.py::freeze_snapshot`, called by `refresh.py` after the commit
  and before `os.replace`: 23 tables, ~10 s, ~290 MB peak RSS on the 26 MB snapshot (refresh
  unit: `MemoryMax=4G`, earlier peak 689 MB). A model failure writes empty frozen tables plus
  `meta.frozen_build_status='failed'` and the swap still happens.
- **Endpoints.** 23 endpoints (the market-pulse strip included) read frozen rows (`_frozen`); no `_cached_compute` is left on a
  model fit. Responses gain `as_of` / `built_at` (`FrozenStamp`); `/api/market-pulse` gains
  `signal_built_at`. Storage and load-error factor tests now upper-case the zone and serve
  only the five fundamental zones (before: any zone with data was fitted on demand).
- **Parity.** On a scratch copy of the live snapshot: 77 calls (every frozen endpoint, all
  five zones, plus the 400 and 503 paths), old code vs frozen tables: 76 identical at
  tolerance 0.0 (bit-identical JSON, including fixed-seed bootstraps and the GBM); the one
  difference is the wording of a 503 `detail` for an unknown zone.
- **Frontend.** `FrozenStamp` under each signal ("as of ..., fitted ...") and research
  ("frozen research, built ..., data to ...") panel.
- **Tests.** Backend 299 -> 313 (2 fuel-join tests moved to da-fair-value, 16 new in
  `tests/test_frozen.py`: second pass success, failure marker, rollback, endpoint replay,
  missing table, missing key, failed-freeze detail, empty pulse strip); da-fair-value 10;
  vitest 172 -> 176.

## 2026-12-10 - Wave 2: battery, spreads and the daily signal tables onto quant-lib

Decisions FP-D1, D3, D4, D6 (`~/quant/docs/audit/wave2/decisions.md`). Not yet in the served
snapshot: the numbers below appear after the next `refresh.py` run and an API restart.
Old: old code; new: new code, same 2026-12-10 market_data. Signal functions were run on scratch
copies of `energy_hub.duckdb` (live file untouched).

**Battery oracle (`analytics/battery.py`).** Now `quant_lib.power.battery.solve_day`, one LP
per local Berlin delivery day (23/24/25 h), `sqrt(0.92*0.92)` per SOC leg, 28 EUR/MWh on
**discharged** energy (was on charge) AND the 1.5 cycles/day cap (scaled to the local day; was
a fixed 3.0 MWh charge cap), days independent from min SOC (was SOC carried over). A
non-optimal day is skipped and counted (`days_failed` in `battery_summary`, the
`/api/imbalance/dispatch` summary and a note on /imbalance); it used to return a zero schedule
shown as a valid day. Previously total P&L 3962.68 EUR (12 UTC days 2026-11-09..22), now
3451.87 EUR on the same 12 days (local days 11-10..21 and 22), 4203.46 EUR on the full 14
local days (11-10..27). Full-window summary: charge hours 42 -> 48, discharge hours 36 -> 40,
avg spread 196.86 -> 174.91, avg buy 155.92 -> 141.78, avg sell 352.77 -> 316.69.

**Spreads (`analytics/spreads.py`, `/api/prices/fuel-switching-eua`, rolling beta).**
Constants replaced by `PRESET_MARKET_DATA`. Identity: css/cds/fss max abs diff 8.5e-14,
multi_zone_spreads identical, fuel-switching SQL diff 0.0. No served number moves.

**Local delivery day (FP-D6).** `power_daily` (peak is now local 08-19, was UTC hours),
`generation_forecast_daily`, `generation_daily`, `imbalance_daily` cut at Berlin midnight
(was UTC). DE-LU base mean abs change 1.29 EUR/MWh, peak 6.90.

**Fuel/EUA joined to power with lag 1 (FP-D3).** The three feature queries in
`fundamental.py` take, per power day D, the last `prices_daily` row dated <= D-1 (ASOF, at most
7 days stale). The sample is unchanged: only days with a same-day TTF (and EUA) print, so
weekends and holidays are not carried forward and n days is the pre-migration n. Same-day kept
on purpose (descriptive): `/generation/zone-ttf-corr`, rolling beta, `spreads_daily`, the FSS
regime buckets. Decomposition, old -> local day -> + lag (DE-LU, n days in brackets):

| | old | local day | + lag 1 |
|---|---|---|---|
| fair-value OLS R2 | 0.7937 (543) | 0.7854 (542) | 0.7992 (542) |
| nonlinear fade Sharpe | 1.778 (292) | 1.662 (291) | 1.291 (291) |
| DE-LU portfolio-leg Sharpe / DSR | 1.740 / 0.4474 (295) | 1.620 / 0.3944 (295) | 1.254 / 0.2571 (295) |
| portfolio Sharpe (OOS) | 4.477 (4.572) (295) | 4.354 (4.458) (295) | 3.770 (3.788) (295) |
| z-score backtest Sharpe, all | 0.073 (542) | 0.112 (541) | -0.096 (541) |
| reBAP signal Sharpe | 4.528 (222) | 4.379 (222) | 4.379 (no fuel input) |

Idea (not done): the weekend/holiday carry-forward of fuel prices is worth a separate study; the
model has no day-of-week term.

Tests: `tests/test_wave2_power.py` (closed-form two-price day, break-even no trade, 25 h day,
cycle cap binding, failed solve skipped and counted, local-midnight cut, preset identity,
lagged join on trading days, stale drop).

## 2026-12-05 - /hedge: TTF hedging-policy backtest; EUA at its true level

**/hedge (Tools).** A flat industrial gas consumer, 19 policies evaluated on the same 48
deliveries (2023-01 to 2026-12) on the real ICE TTF curve: spot (monthly index), monthly
tranches over 3/6/12/18/24 months at 50/75/100 % hedged, and an annual budget fix at the Cal
strip on the first trading day of October. Build-time module `analytics/hedge.py` -> four
`hedge_*` tables; `GET /api/hedge` (policies, monthly and yearly costs) and
`GET /api/hedge/purchases?policy=&delivery_month=` (the trades behind one month, 404 for an
unknown policy or month). Page: KPI row (cost vs spot, dispersion, worst month, worst year
vs budget), monthly cost vs spot and Cal budget, calendar years vs budget, the tranche
scatter for any delivery month, and the sortable policy table.

**Results (2023-26 deliveries).** Spot averaged 42.5 EUR/MWh (sigma 15.9). Every hedge cost
more on average, because the window starts with hedges bought in the 2021-22 crisis: the
Cal-23 budget was fixed at 167.8 against a 2023 spot average of 43.4. The 24-month ladder at
50 % cost +4.9 EUR/MWh over spot but cut the monthly dispersion by a third (sigma 10.5) and
the worst month from 98.6 to 81.6; at 100 % it costs +9.8 for the same sigma as spot. Short
ladders (3-6 months) add dispersion, because they lock in the latest shock.

**Data decisions.** The monthly index is the month contract's settlement on its expiry, two
London business days before delivery (SEP-26 expired 2026-08-27, before the bank holiday;
weekends-only arithmetic gave a day with no print). DB.nomics stops publishing some
contracts weeks before expiry (MAR-26 on 2026-02-02) and keeps printing others after it
(DEC-24 into 2025-11), so the index never takes a staler or later print: it falls back to
the front-month history on the expiry date, then to a print at most two business days
early, else the build raises. DB.nomics holds no contract that expired before late 2022,
hence no deliveries before 2023. Not modelled: margin calls, transaction costs, basis,
volume risk; stated on the page.

**EUA.** The app's EUA was the CO2.L ETC close, 3-5 EUR below the allowance by 2026 (its
entitlement per share decays with its fee). `/prices`, `/spreads` and the multi-zone spreads
now use market-data's `load_eua_calibrated_daily` (ETC rescaled to the EEX auction level),
and the refresh ingests `eex-eua-auctions`, whose fetcher had been frozen at 2025-12-15. Clean
spark and dark spreads move by about -0.37 and -0.9 x the EUA correction (1-4 EUR/t), so by
-0.4 to -1.5 and -1 to -3.6 EUR/MWh; the signal models refit on the next request.

**Header nav rebuilt.** Twelve inline links overflowed the bar below ~1500 px and hid the
right-hand ones (Hedging was off-screen at 1400). Now: Europe inline from 1024 px, US and Tools
as dropdown menus with a one-line description per page (Europe joins them below 1024), the
trigger naming the current page ("Tools / Hedging"), and a `⌘K` / `/` command palette with
keyword search (`rebap` finds Imbalance, `eua` finds Prices). Site map and ranking moved to
`lib/nav.ts`; the external links show only at 1536 px and up.

**Basemap: CARTO raster -> vector, the freight fix.** All five maps (/power, /gas, /us-gas,
/us-power, /us-plants) were showing CARTO's "API KEY REQUIRED" watermark: the keyless raster
endpoint now serves it as a valid 200 PNG, so nothing errored. Replaced the two `TileLayer`s per
map with a MapLibre vector basemap mounted as Leaflet layers (`VectorBasemap`, `lib/basemap.ts`),
split into a base layer and a labels-only layer so place names still sit above the choropleth.
Keyed with the freight CARTO key, OpenFreeMap fallback, maplibre in its own lazy chunk.

**Lint restored.** ESLint had a config but none of its packages in `package.json`, so `npx
eslint` fell through to a global v10 and crashed. Installed the toolchain as devDependencies,
added `npm run lint`, and put lint and vitest in CI next to the build. 193 findings -> 0: 179
were react-refresh on TanStack route files (rule off for `src/routes/**`, the router plugin
owns their HMR); the colour helpers exported from map components moved to `lib/`; the rest
were real: unstable `?? []` memo dependencies (hedge, prices, spreads), `Date.now()` during
render (imbalance), a `let` that is never reassigned, an unused parameter.

Tests: backend 250 -> 284 (`test_hedge.py` 24, `test_hedge_api.py` 10), frontend 139 -> 172
(`lib/hedge.test.ts` 10, `lib/nav.test.ts` 14, `lib/basemap.test.ts` 9). Backend gained the `holidays` dependency.

## 2026-11-01 - Tools: option pricing and the vol surface, moved from quant-portfolio

**Done.** `/pricing` (Black-Scholes and Greeks, CRR, spread options with Margrabe and Kirk,
Heston, LSM American, digital, Asian, Merton, crack 3:2:1 with live calibration) and
`/vol-surface` (parametric surface, 3D) moved here from quant.lbzgiu.xyz, under a new
"Tools" nav group. Backend: `app/pricing.py`, an `APIRouter` mounted with one
`include_router` (main.py stays one module), 13 endpoints at `/api/pricing/*` with the
same paths and shapes as before, wrapping the C++ `pricer_api` binary
(~/quant/pricing/options-pricing-and-simulation) and `crack-options/cli.py calibrate`.
Frontend: the ui primitives the pages need, rewritten without Radix; plotly only in a
lazily loaded chunk (4.6 MB, 1.4 MB gzip) reached from `/vol-surface`.

**Fixed on the way.** The binary returns the vanilla option's gamma, vega and theta for
digitals (its gamma equals its delta at S=K); they are recomputed from the closed form,
tested against finite differences of the binary's own digital price. The Greeks table
labelled vega and rho "per +1pp" and theta "daily" while showing per-unit and per-year
values; the numbers are now converted. S, K <= 0 made the binary print `nan` (a 500);
they are 422 now. A pricer timeout is a 504, a missing binary a 503.

**Found.** The hub's slowapi limiter is not wired (no middleware, no decorator), so the
"120/min" applies nowhere. Pricing therefore caps itself: at most two pricer or
calibration subprocesses at once, 503 when busy. The rest of the API is unthrottled.

Tests: backend 182 -> 241, frontend 77 -> 139.

## 2026-10-29 - Phase 88: Great Britain on /power and /generation

GB is now zone `GB` on the map, in the zone panel and in the generation views. It was the
largest hole: GB left the ENTSO-E Transparency Platform after Brexit, so the 45 ENTSO-E
zones never included it. Data comes from the new market-data fetchers (`gb-market-index`,
`gb-generation`, `ecb-fx`; detail in `shared/market-data/docs/CHANGELOG.md`, 2026-10-29),
now in `INGEST_FETCHERS`.

- **`analytics/gb.py`** reshapes GB into the long formats the ENTSO-E readers already
  produce, so GB flows through `build_power_tables` and the generation builders unchanged
  (the FR-COR pattern). Prices are hourly means of the half-hourly EUR price, and an hour
  with no trades is dropped, not filled. Generation uses the ENTSO-E tech vocabulary:
  transmission and embedded wind are summed into wind, pumped-storage output stays in hydro
  as it does for the ENTSO-E zones, and imports and storage discharge are left out.
- **Same delivery day as everyone else.** ENTSO-E prices land one day behind (the ingest on
  day D covers D-1), while Elexon's index is complete for D-1 from midnight. Uncapped, GB
  alone pushed `/api/power/map`'s `price_date` to a day 45 zones did not have. GB is capped
  at the ENTSO-E zones' last day (`cap_at_day`), and the UTC day in progress is dropped
  (`complete_days_only`) so the current day never shows as a null or night-only base.
- **GB generation is clipped to the ENTSO-E window.** NESO reaches back to 2009, and GB
  alone in the pre-2021 years would have turned the all-zone annual aggregates into GB.
- **The price is labelled for what it is.** The zone panel carries a "Market index" badge
  saying it is the Elexon Market Index Price (EPEX short-term trades), not a day-ahead
  auction price (`ZONE_PRICE_NOTES`). The About sources list carries both required
  attributions.
- **Polygon:** `frontend/scripts/add_gb_zone.py` adds the electricitymaps `GB` feature
  (Great Britain without Northern Ireland, which is in IE-SEM), simplified like the other
  zones.
- **Verified live:** all 46 zones share `price_date` 2026-10-27. GB base was 148.8 EUR/MWh
  that day, against FR 163.8 and NL 160.1. GB on 2026-10-28 averaged 199.6 GBP/MWh
  (238 EUR) in the source table, before the cap.
- Tests: `tests/test_gb.py` (11, pure reshaping and day logic) and the GB name/note cases
  in `scales.test.ts`. The first version of the aware-`now` test agreed with a bug: it
  dropped the timezone instead of converting to UTC. Both were fixed.

**Observed, not changed:** ENTSO-E prices are always a day behind because `fetch_prices`
ends its window at `date.today()`. The next day's auction (published around 12:45 CET)
is never fetched, although it is available at the 13:45 refresh.

## 2026-08-19 - Phases 86+87: the /imbalance signal re-framed, NRV-Saldo wired in, the lag surfaced

**Verified before touching anything**: `nrv-saldo-de` had already been fetched into
`market_data.imbalance_prices_de.nrv_mw` on 2026-08-09 (`market-data/docs/CHANGELOG.md`),
so Phase 87's headline data gap was already closed - it just was not read by anything in
this app, and this module's own docstring still said NULL throughout. Confirmed against
the live table: 417,660 of 442,908 rows populated, 2014-01-01 through today (the
operational feed is current to ~yesterday, unlike quality-assured reBAP).

**Feature drop confirmed live, not just from the 2026-07-31 note**: re-checked
`wind_err_lag1` and `solar_err_lag1` against current production data before removing them
- cv 11.10 and 1.28 respectively (vs. `wind_fc_d` 0.28 and `rebap_dev_lag1` 0.33), so the
prior finding held and had if anything gotten worse.

**`nrv_dev_lag1` was chosen over the raw NRV-Saldo level after checking correlations, not
assumed.** The daily mean level correlates with the reBAP *level* (r=0.30) but barely with
the *excess* this model actually predicts (r=0.09) - the level is largely swallowed by the
same detrending the model already does to reBAP itself. Applying the identical
deviation-from-own-5-day-trend transform used for `rebap_dev_lag1` gets r=0.21 against the
excess, matching `rebap_dev_lag1`'s own 0.23, and lifts in-sample R² from 0.128 (2-feature
base) to 0.150. `build_imbalance_tables()` now aggregates a `nrv_mean_mw` column into
`imbalance_daily`; `compute_rebap_signal` computes the deviation from it at request time,
mirroring how `rebap_dev_lag1` is built from `mean_eur` rather than being precomputed.

**The P&L basis fix (Phase 86) is the one that mattered most for how the page reads.**
`compute_rebap_signal` positioned on the predicted *excess* but booked P&L on the *level*,
so the displayed "naive" comparator was an always-positive-reBAP baseline (Sharpe 24.6)
that dwarfed the model's own Sharpe (3.45) despite the model being directionally right
63-64% of the time on the thing it was actually forecasting. Booking on the excess instead
gives `model` Sharpe 3.70 against a `naive_excess` baseline of **-0.44** (always guessing
above-trend loses money net of cost) - the apples-to-apples comparison the accuracy metric
was already implying. The old always-long-the-level number is kept as `structural_long`,
reported separately with copy stating explicitly that it answers a different question and
is not a comparator - both in the API response shape (renamed keys, not a repurposed
`naive`) and in the UI (a dedicated note, not a 5th tile in the stats grid, and left out of
the equity chart entirely so nothing implies it is plottable against `model`).

**Full feature set change**: `[wind_err_lag1, solar_err_lag1, wind_fc_d, rebap_dev_lag1]` →
`[wind_fc_d, rebap_dev_lag1, nrv_dev_lag1]`. Net effect on real data: accuracy 63.0% → 64.3%,
every remaining coefficient's cv under 0.5 (none were before).

**Publication lag**: `/imbalance` now shows "Data through `<date>` (`<N>`d behind real
time)" computed client-side from `imbalance_latest.current_ts` (already in the payload -
no backend change needed), styled as a neutral note rather than the amber staleness
banner, since the ~2-3 week lag is `StaleBanner`'s (48h refresh-pipeline) province a
structural property of quality-assured Netztransparenz data. Checked and confirmed: there
is no lower-latency reBAP series (the fetcher's own docstring already established "no
Betrieblich reBAP endpoint" on 2026-07-26); NRV-Saldo is the one series on this API with a
near-real-time variant, which is exactly why it was worth ingesting even though it cannot
make reBAP itself live.

**Schema drift caught by actually rebuilding, not just running fixture tests**:
`refresh.py:_write_imbalance` carries its own `CREATE TABLE imbalance_daily` DDL,
independent of the DataFrame shape `build_imbalance_tables()` returns. The fixture DB in
`tests/conftest.py` creates the table directly and never exercises this path, so the extra
`nrv_mean_mw` column passed every test and only broke on `scripts/refresh.py
--skip-ingest` (`BinderException: table imbalance_daily has 5 columns but 6 values were
supplied`). Fixed by adding the column to the DDL; the duplication itself is unchanged and
worth remembering next time `imbalance_daily`'s shape moves.

**Verified live**: `energy-api` restarted, `/api/imbalance/signal` serves the new shape at
energy.lbzgiu.xyz; frontend rebuilt and deployed; Playwright pass against the live page -
zero console errors/warnings, lag banner reads "Data through 2026-07-27 (23d behind real
time)", signal section renders the 3-feature coefficient table and the structural-long
context note as designed.

**Artifacts:** `backend/analytics/imbalance.py`, `backend/app/schemas.py`,
`backend/app/main.py`, `backend/scripts/refresh.py` (added `nrv-saldo-de` to
`INGEST_FETCHERS`, fixed the `imbalance_daily` DDL), `backend/tests/conftest.py`,
`backend/tests/test_endpoints.py`, `backend/tests/test_refresh_fetchers.py`,
`frontend/src/lib/api.ts`, `frontend/src/routes/imbalance.tsx`. 171 backend tests green,
97 frontend tests green, `ruff check`/`ruff format --check` clean, `tsc -b` clean.

## 2026-08-05 - reBAP attribution corrected across every user-facing surface

The 2026-07-31 entry below swapped the reBAP *fetcher* from `smard-imbalance-de` to `rebap-de`
(Netztransparenz) but left every human-readable credit pointing at SMARD. The app was therefore
serving Netztransparenz data under a SMARD byline for five days: the About modal in `__root.tsx`,
the /imbalance header and "What is reBAP?" explainer, the landing-page card description and its
`SOURCES` chip row, the README summary line, dashboard table and source table, and the data-source
list in `CLAUDE.md`.

Worth stating plainly because a mis-credit here is not cosmetic: SMARD module 4169 is the DE/LU
day-ahead price, so crediting SMARD asserts the page is showing the very series the July
post-mortem established it is *not* showing. The README additionally credited SMARD for "realised
renewable generation + load", which the app has never sourced from SMARD - generation and the
day-ahead forecasts both come from ENTSO-E (`entso-e-gen-full`, `power_generation_forecast`). No
SMARD fetcher remains in `INGEST_FETCHERS`; SMARD contributes nothing to this app.

Every remaining SMARD mention is now deliberate: the post-mortem docstrings, the
`DISABLED_FETCHERS` guard in `test_refresh_fetchers.py`, and the historical entries below, which
are left as written. `CLAUDE.md`'s data-source row now carries the "not SMARD, and why" note plus
the ~2-week quality-assured publication lag, so the next reader does not re-derive it.

**Artifacts:** `frontend/src/routes/__root.tsx`, `frontend/src/routes/imbalance.tsx`,
`frontend/src/routes/index.tsx`, `README.md`, `CLAUDE.md`, `docs/INTERVIEW_PREP_ENERGY.md`.
`npm run build` (tsc -b) clean.

## 2026-08-03 - Corsica surfaced on /map: a zone with no price, and the map says why

Follow-on to the ingest entry below. The FR-COR polygon no longer carries `"displayAs": "FR"`, so
Corsica is now its own zone on the map instead of being painted with mainland French numbers.

**The problem this had to solve.** Four of the six map metrics are price-based, and Corsica has no
price and never will. Colouring it in the `#374151` missing-data grey would have been actively
misleading: it implies a feed someone could go and fix. So no-price zones get a dedicated fill
(`#2f2a3d`) plus a **dashed stroke** under price metrics only, a legend entry of their own, and a
tooltip that states the reason rather than the symptom ("No market price - EDF SEI island system,
clears inside FR"). Under generation metrics they colour normally, because that data does exist -
verified in the browser: Corsica renders `#2f2a3d` + `stroke-dasharray="4 3"` on Price and `#92400e`
with a normal solid stroke on Renewable %, and it is the only one of the 45 paths treated that way.

**One `zoneStyle()` for three call sites.** Path styling was previously built inline in three
places (initial render, data-change re-style, mouseout restore). With a dash in play that is a drift
waiting to happen - the mouseout handler would have quietly restored a solid stroke. They now share
one helper. Incidentally fixed a latent bug there: mouseout compared `zone` while every other site
compared `dataZone`, which only ever agreed because FR-COR was the sole `displayAs` user.

**New Island tab.** `UnifiedZonePanel` swaps Price for an "Island system" tab backed by a new
`/api/island/{zone}` endpoint and `analytics/island.py`. It shows cable import and cable share as
the headline (the cable is the island's cheap marginal supply, so its share is the nearest thing to
a price signal), the 14-day supply stack, the intraday shape, and cable share since 2019. The
intraday chart earns its place: the cable runs near flat while oil swings from ~118 to ~250 MW, so
the link is baseload and the local diesel fleet absorbs the entire daily load shape; midday solar
(190 MW mean at h12, against 168 MW of oil) pushes both down. Price queries are gated with
`enabled: !noPrice` so they stop 404ing on every selection, and the active tab is **derived, not
stored** - the panel is not remounted between zones, so a user sitting on Price who clicks Corsica
would otherwise land on a tab that cannot render. Verified both directions in the browser.

**The gap is drawn, not hidden.** `island_daily` is reindexed over the full calendar so the 565
missing days exist as NULL rows, and the monthly rollup emits `share: null` for empty months, so
recharts breaks the line instead of drawing a clean segment across 19 months EDF never published.
That was the single most misleading thing this chart could have done. `gap_days` and `profile_days`
are surfaced in the API so the UI states the gap in prose and never implies a year of evidence
behind a profile currently built on 15 days.

**Also deliberate:** `MapMetric`/`isPriceMetric` moved from `EuroMap.tsx` to `lib/scales.ts` and the
history rollup to `lib/island.ts`, purely so the logic is testable - vitest runs `environment: 'node'`
here and importing Leaflet or recharts into a test blows up on `window is not defined`.

**Verification:** 171 backend tests (+30), 97 frontend tests (+37), zero console errors or warnings
across a full browser walkthrough of both zone types and all six metrics.

## 2026-08-03 - Corsica (FR-COR) ingested as a 46th generation zone

**Question:** "do we have data in Corsica?" No. `power_latest` and `generation_latest` both held exactly
45 zones, FR only; `market_data` had no `FR-COR` row in `power_prices` or `power_generation_actual`.
The island appeared on `/map` solely because `bidding_zones.geojson` carries an `FR-COR` polygon with
`"displayAs": "FR"`, which `EuroMap.tsx` resolves to mainland French numbers. `scales.ts:105` had a
`'FR-COR': 'Corsica (France)'` label that nothing could reach.

**Source hunt.** RTE/ODRE eco2mix is a dead end: `eco2mix-regional-tr`, `eco2mix-regional-cons-def` and
`consommation-quotidienne-brute-regionale` all carry exactly the 12 mainland regions. Corsica is an EDF
SEI territory, not an RTE balancing region. EDF's own portal has also moved - `opendata-corse-outremer.edf.fr`
now 302s to `opendata.edf.fr`, whose Opendatasoft v2.1 API returns **410 Gone** and v1 returns 404. The
portal was rebuilt on **data-fair**: `https://opendata.edf.fr/data-fair/api/v1/datasets/{slug}/lines`,
`size` hard-capped at 10000, paging via a server-issued `next` cursor.

**What the two usable datasets actually are.** Neither is sufficient alone, which is the whole design
constraint:
- `production-delectricite-par-filiere-en-temps-reel`: 15-min, refreshed ~every 15 min, **rolling
  14-day window only** (1,344 rows). Server-side history is not retained, so it has to be accumulated
  locally. Publishes Paris local time with offset.
- `production-d-electricite-par-filiere-et-couts-de-production-au-pas-horaire-corse`: hourly, 52,608
  rows, 2019-01-01 to **2024-12-31 and frozen** (its `updatedAt` of 2026-02-24 is a metadata touch, not
  new data). Publishes UTC.

That leaves a **permanent unfillable gap, 2025-01-01 to 2026-07-19**. Verified there is no third source.

**Rejected: the production-cost series.** The history set carries `cout_moyen_de_production_eur_mwh`,
tempting as a marginal-cost proxy for an island system. It is non-null for exactly **8,759 rows -
calendar 2019 - and then stops**. Ingesting it would create a price-like column that silently dies
after one year, on a zone whose defining property is that it has no price. Left out deliberately.

**Rejected: `cross_border_flows` for the cables.** ENTSO-E has no Corsican border at all (FR's only
entries are BE, CH, DE-LU, IT-NORD - SACOI and SARCO are absent entirely), and EDF publishes cable flow
as a single **net scalar** with no per-cable or per-counterparty split. Writing it as a directional
FR-COR<->IT-SARD pair would have fabricated the counterparty. New `island_net_imports` table instead
(ts, zone, net_import_mw; positive = importing). It is also kept out of the fuel mix, so `total_mw`
stays domestic generation, consistent with every other zone.

**Fuel mapping.** Both `moteur_diesel` and `tac` (fioul combustion turbines) burn oil products and map
to `oil`; `micro_hydro` folds into `hydro`. Two source columns collapsing onto one tech means the
mapper must **sum**, not overwrite - a naive dict build silently drops most of Corsica's thermal fleet.
EDF also meters distributed PV and wind net of self-consumption and publishes small negatives overnight
(-1.06 MW of PV at 23:00), so readings are clamped at zero **per source column before summing**, or an
artifact on one column would cancel real output on another sharing its tech. Net cable flow is never
clamped: negative there is a real export.

**Installed capacity.** ENTSO-E's `installed_generation_capacity` excludes Corsica, so annual snapshots
are derived from the RNIPSE registry (1,020 installations, `puismaxinstallee` published in **kW**) as a
cumulative sum by commissioning date, minus anything disconnected by that year end. Yields solar
198 -> 281 MW (2019 -> 2026) and wind 18 -> 29.7 MW, both consistent with the real fleet. Only solar and
wind are stored: the table has no oil column, so the diesel/TAC fleet (~413 MW, the island's largest)
has nowhere to go. Capacity factors only use wind and solar, so no consumer is affected.

**Result.** 269,760 generation rows and 53,952 cable-flow rows, 2019-01-01 to present. Daily means:
oil 106.5 MW (peak 313), hydro 52.1 (peak 213), solar 30.3 (peak 183), wind 1.8, biomass 0.5; net
imports average 73.3 MW, range -27 to +155. Re-running is idempotent (row count unchanged). Latest day:
209.5 MW oil, 70 MW solar, 29.8% renewable on 299.3 MW total. `analytics/generation.py` needed **no
change** - it is keyed on `zone` and picked FR-COR up as the 46th zone automatically.

**Not done, deliberately.** The geojson still aliases the polygon to FR, so the map is visually
unchanged. Un-aliasing it means four of the six map metrics (Price, Range, Neg-hrs, 2yr-rank) need a
"no price exists" fill distinct from "data missing", plus conditionally hiding the price stats, 48h
price chart and daily price range in `UnifiedZonePanel`. That is more special-casing than the zone
returns on a price-centric map; surfacing Corsica in generation-only content is the cheaper option.
The one behavioural change today: `/power`'s headline weighted RE% and carbon intensity now include
FR-COR, which is ~0.1% of European generation by MW weight.

## 2026-07-31 - Refresh runtime: 2-3 hours to ~1 minute of fetching (gen-full progress marker)

**Problem:** Each twice-daily refresh took 2-3 hours, entirely inside `entso-e-gen-full`. The 13:45 run
routinely finished after 16:00 and the 20:15 run after 23:00, so the box spent ~25% of its day on the
job and `energy-refresh.timer` showed no next elapse because the service was still activating.

**Cause:** `fetch_generation_full` took its per-zone incremental start from the freshness of that zone's
`tech='nuclear'` rows. That marker is wrong in two independent ways. **31 of the 45 zones have no
nuclear fleet at all** (all Nordic and Italian zones, PL, PT, DK, the Baltics, AT, IE-SEM, GR, HR and
the Balkans), so `latest_stored_date` returned NULL and `effective_from` fell back to
`_GEN_FULL_DEFAULT_START` = 2021-01-01 on *every single run*. Worse, zones that **retire** nuclear
freeze their marker at the shutdown date: DE-LU - the most important zone in the app - sat at
**2023-04-15**, the day Germany shut its last reactors, re-fetching 3+ years per run with the window
growing by a day every day. Net effect: ~64,000 zone-days of monthly ENTSO-E chunks re-fetched twice a
day, every day, to UPSERT rows that already existed (31 no-nuclear zones x 2,037 days, plus DE-LU's
1,203, against ~20 for the 13 zones whose marker actually worked). The backfill had been *complete* since well before
this; the job was re-doing it perpetually. The gen-full subprocess output is captured rather than
streamed to the journal, so none of this was visible in the logs - only the multi-hour gap between
"ingest entso-e-scheduled: OK" and "ingest entso-e-gen-full: OK".

**Fix:** New `_gen_full_progress()` in `market-data/fetchers/entso_e.py` takes the max ts over
non-wind/solar techs. wind/solar are excluded because they predate this fetcher (an earlier
wind/solar-only ingest wrote them), so their freshness would falsely signal that the full-mix backfill
had reached a zone; every zone has at least one other tech, so the marker resolves for all 45. A 3-day
lookback buffer (`_GEN_FULL_REFETCH_DAYS`) is subtracted so ENTSO-E's revisions to recent actuals are
still picked up - the one real risk of tightening the window. Per-run work drops from ~65,000 zone-days
to **217** (99.7% less); 44 of 45 zones now fetch a 4-day window, and only AL fetches more (41 days,
because its ENTSO-E publication genuinely stops at 2026-06-23).

**Measured:** `ingest.py entso-e-gen-full` standalone: **54 seconds**, against 2-3 hours before.
Caveat on that number: inside a full refresh, gen-full runs straight after `entso-e-prices`, `-ntc` and
`-scheduled` have all just hammered the same API, so it can land in ENTSO-E's 429 backoff ladder
(`_RATE_LIMIT_BACKOFF = [60, 120, 240, 480]`) and sit in `clock_nanosleep` for several minutes. That is
the API pushing back, not the fetcher being stuck, and it is bounded by the per-fetcher timeout. The
54s figure is the fetch cost proper; a sequential run should be budgeted higher.

**Also:** ENTSO-E NTC and scheduled-flow fetches were hitting the flat 600s subprocess ceiling and
failing silently every few runs (verified in the journal for 2026-07-29: both logged "timed out after
600s" and the run continued as if nothing happened). `refresh.py` now carries a per-fetcher
`INGEST_TIMEOUTS` map with both raised to 1800s, and
gen-full lowered 10800s to 1800s (the 3h ceiling only ever made sense for the broken marker, and it sat
above the new unit timeout where it could never fire).

**And a second hang, unrelated to ingest:** a refresh was observed stuck for 14 minutes with 1s of CPU,
blocked in `poll()` *after* the ingest phase. The rebuild phase makes unbounded HTTP calls (Open-Meteo
heat risk, EIA us_power and us_plants) with no per-request timeout, so a slow external API hangs the job
indefinitely; the unit then sits in `activating` and `systemctl list-timers` shows no NEXT elapse, which
is precisely how a stuck run stays invisible. Added `TimeoutStartSec=3600` to `energy-refresh.service`
so any hang fails the unit and the next firing recovers (the job is idempotent). Per-request timeouts on
those calls are still missing and would be the better fix.

**Not the timeouts, after all:** `congestion_daily` sits a day behind `power_daily`, and the raised
timeouts did not close that gap - after a run where both fetches returned OK, `scheduled_exchanges`
still maxes at 2026-07-29 against 2026-07-30 for `ntc_dayahead` and `power_prices`. ENTSO-E publishes
scheduled commercial exchanges a day later than day-ahead prices, so the congestion lag is inherent to
the source and is not a bug to chase. The timeout fix stands on its own evidence.

**Operational trap worth knowing:** `energy-refresh.timer` declares `Requires=energy-refresh.service`,
so `systemctl stop energy-refresh.service` - the obvious response to a stuck run - also stops the
**timer** and silently kills the schedule. All four freight timers share this pattern, so it was
documented in the service header rather than changed unilaterally. After stopping the service, always
`systemctl start energy-refresh.timer` and confirm a NEXT elapse.

**Note:** the generation backfill is complete - all 45 zones span 2020-12-31 to present, 25.7M rows.
The "backfill in progress for the 27 non-core zones" note in `CLAUDE.md` was stale and has been
corrected, with a warning not to revert the marker to a single tech.

**Artifacts:** `market-data/fetchers/entso_e.py` (`_gen_full_progress`, `_GEN_FULL_MARKER_EXCLUDED`,
`_GEN_FULL_REFETCH_DAYS`), `market-data/tests/test_gen_full_progress.py` (7 new unit tests, stubbed
connection, no DB), `energy/backend/scripts/refresh.py` (`INGEST_TIMEOUTS`), `energy/CLAUDE.md`.
37 market-data tests, 141 energy tests passing.

## 2026-07-31 - Revalidation of Phases 55 and 65 on real reBAP (retracts the published findings)

**Context:** On 2026-07-26 the `smard-imbalance-de` fetcher was found to be ingesting the wrong series. SMARD module 4169 is the DE/LU **day-ahead price**, not reBAP, and `imbalance_prices_de.settlement_eur_mwh` was verified bit-identical to `power_prices` for DE-LU across 28,440 hours. Every result on /imbalance published before that date was computed on the day-ahead price wearing a reBAP label. The table has since been repopulated from the Netztransparenz `NrvSaldo/reBAP` endpoint (439,960 quarter-hourly rows, 2014-01-01 to 2026-07-20, single-source). Two more defects were found on 2026-07-31 and fixed: `refresh.py` still listed the disabled `smard-imbalance-de` and never called `rebap-de`, so /imbalance had frozen at 2026-07-20 and every refresh run raised; and `entso-e-hydro` was missing from the same list, freezing the hydro tables at 2026-06-14 for seven weeks.

**Method:** The poisoned input is exactly reconstructible (it *was* the DE-LU day-ahead price), so both phases were re-run twice over an identical 2024-07-20..2026-07-20 window: once on real reBAP, once with `imbalance_daily.mean_eur` swapped for `power_daily.base_eur`. Every other table was left untouched, isolating the data defect from drift elsewhere. The reconstruction reproduces the published numbers closely (Phase 55: n_oos 664, naive positive rate 99.6%, naive Sharpe 39.77 vs 39.6 published; Phase 65: Q5-Q1 differential 27.2 vs 27 published), which validates the comparison.

**Found - Phase 55 (reBAP renewable forecast-error signal). The headline mechanism does not survive.** On real reBAP, OOS excess-direction accuracy is **62.7% vs a 48.6% naive baseline** (n_oos 667), down from the published 70.3% vs 50.5%. Sharpe 3.16 (vs 4.03 on the poisoned series) and max drawdown nearly triples, -3,177 vs -1,132 EUR. But the damage is in the coefficients, not the headline. `wind_err_lag1` - the feature the entire phase was named for - collapses from -1.534 (cv 0.39, stable) to **-0.129 with cv 9.36, i.e. indistinguishable from noise**. `solar_err_lag1` **flips sign**, -0.771 to +1.707, and is unstable in both runs. Only `wind_fc_d` (-0.94 to -1.02, cv 0.13 to 0.27) and `rebap_dev_lag1` (+0.294 to +0.153, cv 0.20 to 0.34) keep their sign and stability. **The surviving signal is a day-ahead wind-forecast-level effect plus mean-reversion in reBAP's own deviation - not a forecast-error effect.** The phase's title and its "coefficient signs are economically motivated" narrative are retracted. Separately, the published claim that all four features were stable (cv < 1) was already false on its own data: `solar_err_lag1` had cv 1.63 there too.

**Found - Phase 65 (reBAP vs DA z-score correlation). Right answer, wrong reason; numbers restated.** Pearson r is **0.398 on real reBAP vs 0.387 on the reconstructed poisoned series** - essentially unchanged, so the published r=0.42 was not far off by luck. But the published *interpretation* ("DA prices in the shortfall at gate closure, reBAP prices it in real-time") described a cross-market linkage that the data could not have shown: it was correlating a DA fundamental-model residual against the DA price itself. Only now is it genuinely cross-market. Restated on real reBAP: Spearman 0.221, and the quintile spread widens to **43.5 EUR/MWh** (Q1 92.8 to Q5 136.3) from the published 27. The published "near-monotonic" description is retracted - the response is **not** monotone in either run (real: 92.8, 94.9, 89.6, 107.6, 136.3; Q3 sits below Q1). The effect is concentrated almost entirely in the top quintile, and Spearman well below Pearson confirms it is carried by extreme episodes rather than a uniform rank relationship.

**Found - a methodological defect independent of the data.** `compute_rebap_signal` takes its position from predicted *excess* (`analytics/imbalance.py:241`) but books P&L on the *level* (line 244), while measuring accuracy on excess (line 262). Since reBAP's daily mean is positive on 97.9% of days in the last two years, booking on the level reintroduces into the P&L exactly the structural long bias the phase removed from the accuracy metric. Re-booking the same positions against the excess they actually predict: Sharpe **3.34** on real reBAP (positions 54.1% long, so the bias is milder than feared) against a naive-on-excess Sharpe of **-0.47**. The signal survives the correction and the honest Sharpe is marginally *better*. On the poisoned series the same correction moved Sharpe 4.03 to 7.47, so the two bases diverge sharply and reporting them interchangeably is not safe.

**Real reBAP, for the record** (the distribution the old series never had): 18.3% of quarter-hours are negative, quarter-hourly range -8,271 to +24,455 EUR/MWh, daily mean positive on 94.8% of all days and 97.9% of the last two years. The old series was positive 99.6% of days with none of the tails.

**Decision:** Phase 55's forecast-error framing is retracted; the signal is kept but must be re-described around `wind_fc_d` and mean-reversion. Phase 65's finding stands and its numbers are restated above. Two follow-ups moved to ROADMAP: settle the P&L basis in `compute_rebap_signal`, and surface the ~11-day Netztransparenz publication lag in the /imbalance UI - the quality-assured reBAP is inherently ~2 weeks behind, which the page currently does not say.

**Artifacts:** `backend/scripts/refresh.py` (`INGEST_FETCHERS` / `INGEST_TIMEOUTS`, `smard-imbalance-de` to `rebap-de`, `entso-e-hydro` added, ENTSO-E NTC/scheduled timeouts 600s to 1800s), `backend/analytics/imbalance.py` (corrected module docstring), `backend/tests/test_refresh_fetchers.py` (6 new guards; verified to fail against the old list). 141 tests passing.

## 2026-11-01 - Moved from PROJECTS.md registry row (2026-11-01)

Verbatim from the registry row (status/headline text; shortened there, kept here):

> **Energy Hub**: /gas (AGSI+ storage choropleth + ENTSOG flows + LNG terminals + UGS facilities), /power (unified 45-zone DA price/generation choropleth, ENTSO-E, congestion + interconnections), /generation (full fuel mix incl. nuclear via A75), /spreads (CSS/CDS/FSS + nonlinear fair-value signal research arc), /prices (TTF/EUA/coal/HH), /imbalance (German reBAP + battery oracle + trend-deviation signal), US cluster (/us-gas, /us-power, /us-plants). ENTSO-E generation backfill **complete** (45 zones, 2020-12-31 to present, verified 2026-07-31); Corsica (FR-COR) is a 46th generation-only zone with no market price (EDF SEI, no ENTSO-E coverage). `energy-api` :8004, twice-daily refresh timer. `/imbalance`'s signal was reworked 2026-08-19 (dropped two noise features, added an NRV-Saldo one, fixed the P&L basis - see `energy/docs/CHANGELOG.md`).

## 2026-12-10 - Significance stack and Sharpe closures moved onto quant-lib

The local `_per_obs_sharpe`, `_psr`, the bootstrap CI and the DSR in
`analytics/fundamental.py`, and the 13 inline Sharpe closures (`fundamental.py`,
`imbalance.py`), now call `quant_lib.validation` (wave 1 of the 2026-12 `~/quant` audit,
`~/quant/docs/audit/wave1/`). One helper, `analytics/sharpe_payload.py`, maps NaN to
`None` so the JSON stays valid; rounding stays in energy.

**One number change, deliberate.** The numpy closures used the population standard
deviation (ddof=0); quant-lib and the pandas sites use the sample one (ddof=1). Every
backtest uses ddof=1 now, so the /spreads and fundamental-backtest Sharpes that came from
those closures read lower by `sqrt((n - 1) / n)`: 0.2 to 0.7 % for n = 70 to 250 days.
Bootstrap CI, PSR and DSR are identical: a deep diff of 69 payloads computed on the live
`energy_hub.duckdb` before and after gave 0 differences with the ddof=0 rescaling, which
was then removed.
