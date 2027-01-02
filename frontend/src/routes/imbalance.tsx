import { createFileRoute } from '@tanstack/react-router'
import { useQuery } from '@tanstack/react-query'
import { useMemo, useState } from 'react'
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ComposedChart,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { api, type ImbalanceDailyPoint, type ImbalanceRecentPoint, type ImbalanceHourlyPoint, type BatteryHourlyPoint, type ImbalanceMonthlyRow, type RebapSignalResponse, type RebapEquityPoint, type RebapZscoreCorrelationResponse, type RebapZscoreDoseBucket, type RebapZscoreScatterPoint } from '@/lib/api'
import { EstimateCard } from '@/components/imbalance/EstimateCard'
import { StaleBanner } from '@/components/StaleBanner'
import { clockLabel, deliveryTime, parseUtc } from '@/lib/deliveryTime'
import { shortDay } from '@/lib/freshness'
import { withEstimatedDays } from '@/lib/imbalanceEstimate'
import { FrozenStamp } from '@/components/FrozenStamp'

export const Route = createFileRoute('/imbalance')({
  component: ImbalanceDashboard,
})

type Window = '3M' | '1Y' | '2Y'
const WINDOWS: Window[] = ['3M', '1Y', '2Y']

function cutoffDays(w: Window): number {
  return w === '3M' ? 90 : w === '1Y' ? 365 : 730
}

function fmt(v: number | null | undefined, digits = 0): string {
  if (v == null) return '--'
  return `${v.toFixed(digits)} €/MWh`
}

function ImbalanceDashboard() {
  const [window, setWindow] = useState<Window>('1Y')

  const { data, isLoading, error } = useQuery({
    queryKey: ['imbalance'],
    queryFn: api.imbalance,
    staleTime: 15 * 60 * 1000,
  })

  // The one query here that polls: a new quarter-hour is estimated every 15 minutes.
  const estimate = useQuery({
    queryKey: ['imbalance-estimate'],
    queryFn: api.imbalanceEstimate,
    staleTime: 5 * 60 * 1000,
    refetchInterval: 5 * 60 * 1000,
  })

  const { data: dispatchData } = useQuery({
    queryKey: ['imbalance-dispatch'],
    queryFn: api.imbalanceDispatch,
    staleTime: 15 * 60 * 1000,
  })

  const { data: profileData } = useQuery({
    queryKey: ['imbalance-profile'],
    queryFn: api.imbalanceProfile,
    staleTime: 60 * 60 * 1000,
  })

  const { data: monthlyData } = useQuery({
    queryKey: ['imbalance-monthly'],
    queryFn: api.imbalanceMonthly,
    staleTime: 6 * 60 * 60 * 1000,
  })

  const { data: signalData } = useQuery({
    queryKey: ['imbalance-signal'],
    queryFn: api.imbalanceSignal,
    staleTime: 60 * 60 * 1000,
  })

  const { data: corrData } = useQuery<RebapZscoreCorrelationResponse>({
    queryKey: ['rebap-zscore-corr'],
    queryFn: api.imbalanceRebapZscoreCorr,
    staleTime: 60 * 60 * 1000,
  })

  // wall clock read once at mount (a lazy initialiser, not a render-time impure call):
  // staleness and lag are stated in whole days, a page left open does not need ticking
  const [now] = useState(() => Date.now())
  const latest = data?.latest
  const recent = data?.recent ?? []
  const daily = data?.daily ?? []

  const recentChart = buildRecentChart(recent)
  const dailyChart = withEstimatedDays(buildDailyChart(daily, window), estimate.data?.daily ?? [])

  // Quality-assured reBAP structurally lags ~2 weeks at the source (Netztransparenz) - this is
  // a publication characteristic, not a refresh-pipeline problem, so it gets its own neutral
  // note; StaleBanner turns amber only when the lag passes what the source normally shows.
  const lagDays = latest?.current_ts
    ? Math.floor((now - new Date(latest.current_ts).getTime()) / 86400000)
    : null
  const latestDateStr = latest?.current_ts ? latest.current_ts.slice(0, 10) : null
  const latestDay = latestDateStr ? shortDay(latestDateStr, new Date(now)) : 'latest day'

  return (
    <div className="h-full overflow-y-auto bg-background">
      <div className="max-w-4xl mx-auto px-4 py-6 space-y-6">
        {/* Header */}
        <div>
          <h1 className="text-lg font-semibold text-foreground">German reBAP Imbalance Prices</h1>
          <p className="text-xs text-muted-foreground mt-0.5">
            15-minute balancing settlement prices from Netztransparenz (the four German TSOs)
          </p>
        </div>

        <EstimateCard
          data={estimate.data}
          now={Math.max(estimate.dataUpdatedAt, estimate.errorUpdatedAt)}
          loading={estimate.isLoading}
          failed={estimate.isError}
        />

        {/* Now cards */}
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
          <NowCard
            label="Latest settled reBAP"
            value={latest ? fmt(latest.rebap_eur_mwh) : isLoading ? 'Loading...' : '--'}
            highlight
          />
          <NowCard label={`Mean, ${latestDay}`} value={fmt(latest?.today_mean)} />
          <NowCard label={`Min, ${latestDay}`} value={fmt(latest?.today_min)} />
          <NowCard label={`Max, ${latestDay}`} value={fmt(latest?.today_max)} />
        </div>

        {latestDateStr && (
          <div className="text-xs text-muted-foreground bg-muted/20 border border-border/60 rounded px-3 py-2">
            Settled prices through {latestDateStr}{lagDays != null ? ` (${lagDays}d behind real time)` : ''}.
            Netztransparenz publishes them weeks after delivery. Everything below is settled prices, except
            the amber line of the daily chart.
          </div>
        )}

        <StaleBanner datasetKey="imbalance" variant="inline" />

        {error && (
          <div className="text-xs text-destructive bg-destructive/10 border border-destructive/20 rounded px-3 py-2">
            API unavailable
          </div>
        )}

        {/* Recent 15-min chart */}
        <div className="bg-card border border-border rounded-lg p-4">
          <p className="text-xs text-muted-foreground mb-3">
            Settled prices, 15-minute resolution (last 10 settled days)
          </p>
          {isLoading ? (
            <Placeholder />
          ) : recentChart.length > 0 ? (
            <ResponsiveContainer width="100%" height={200}>
              <AreaChart data={recentChart} margin={{ top: 4, right: 4, bottom: 4, left: 0 }}>
                <defs>
                  <linearGradient id="recentGrad" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#06b6d4" stopOpacity={0.3} />
                    <stop offset="95%" stopColor="#06b6d4" stopOpacity={0.0} />
                  </linearGradient>
                </defs>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis
                  dataKey="label"
                  tick={{ fontSize: 9, fill: '#64748b' }}
                  tickLine={false}
                  interval={Math.floor(recentChart.length / 8)}
                />
                <YAxis
                  tick={{ fontSize: 9, fill: '#64748b' }}
                  tickLine={false}
                  width={42}
                  tickFormatter={(v) => `${v}`}
                />
                <Tooltip
                  contentStyle={{ background: '#0f1117', border: '1px solid #1e293b', fontSize: 10 }}
                  formatter={(v) => {
                    const n = typeof v === 'number' ? v : null
                    return n != null ? [`${n.toFixed(1)} €/MWh`, 'reBAP'] : ['--', 'reBAP']
                  }}
                />
                <Area
                  type="monotone"
                  dataKey="rebap"
                  stroke="#06b6d4"
                  strokeWidth={1}
                  fill="url(#recentGrad)"
                  dot={false}
                  name="reBAP"
                />
              </AreaChart>
            </ResponsiveContainer>
          ) : (
            <Placeholder text="No recent data" />
          )}
        </div>

        {/* Daily history chart */}
        <div className="bg-card border border-border rounded-lg p-4">
          <div className="flex items-center justify-between mb-3">
            <p className="text-xs text-muted-foreground">Daily mean / range</p>
            <div className="flex items-center gap-1">
              {WINDOWS.map((w) => (
                <button
                  key={w}
                  onClick={() => setWindow(w)}
                  className={`px-1.5 py-0.5 rounded text-xs ${
                    w === window
                      ? 'bg-primary text-primary-foreground'
                      : 'text-muted-foreground hover:text-foreground hover:bg-secondary'
                  }`}
                >
                  {w}
                </button>
              ))}
            </div>
          </div>
          {isLoading ? (
            <Placeholder />
          ) : dailyChart.length > 0 ? (
            <ResponsiveContainer width="100%" height={220}>
              <ComposedChart data={dailyChart} margin={{ top: 4, right: 4, bottom: 4, left: 0 }}>
                <defs>
                  <linearGradient id="rangeGrad" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#06b6d4" stopOpacity={0.15} />
                    <stop offset="95%" stopColor="#06b6d4" stopOpacity={0.0} />
                  </linearGradient>
                </defs>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis
                  dataKey="price_date"
                  tick={{ fontSize: 9, fill: '#64748b' }}
                  tickLine={false}
                  interval={Math.floor(dailyChart.length / 7)}
                  tickFormatter={(v: string) => v?.slice(5) ?? ''}
                />
                <YAxis
                  tick={{ fontSize: 9, fill: '#64748b' }}
                  tickLine={false}
                  width={42}
                  tickFormatter={(v) => `${v}`}
                />
                <Tooltip
                  contentStyle={{ background: '#0f1117', border: '1px solid #1e293b', fontSize: 10 }}
                  formatter={(v, name) => {
                    const n = typeof v === 'number' ? v : null
                    const label = name === 'est' ? 'Mean, estimated' : name === 'mean' ? 'Mean' : name === 'min' ? 'Min' : 'Max'
                    return n != null ? [`${n.toFixed(1)} €/MWh`, label] : ['--', label]
                  }}
                />
                <Area
                  type="monotone"
                  dataKey="max"
                  stroke="transparent"
                  fill="url(#rangeGrad)"
                  fillOpacity={1}
                  dot={false}
                  name="max"
                />
                <Area
                  type="monotone"
                  dataKey="min"
                  stroke="transparent"
                  fill="#0f1117"
                  fillOpacity={1}
                  dot={false}
                  name="min"
                />
                <Line
                  type="monotone"
                  dataKey="mean"
                  stroke="#06b6d4"
                  strokeWidth={1.5}
                  dot={false}
                  name="mean"
                />
                <Line
                  type="monotone"
                  dataKey="est"
                  stroke="#f59e0b"
                  strokeWidth={1.5}
                  strokeDasharray="4 2"
                  dot={false}
                  name="est"
                />
              </ComposedChart>
            </ResponsiveContainer>
          ) : (
            <Placeholder text="No daily history" />
          )}
          <div className="flex items-center gap-4 mt-2 text-xs text-muted-foreground">
            <span className="flex items-center gap-1">
              <span className="w-4 border-t-2 inline-block" style={{ borderColor: '#06b6d4' }} /> daily mean
            </span>
            <span className="flex items-center gap-1">
              <span className="w-3 h-2 bg-cyan-400/15 inline-block rounded-sm" /> daily min/max range
            </span>
            {(estimate.data?.daily.length ?? 0) > 0 && (
              <span className="flex items-center gap-1">
                <span className="w-4 border-t-2 border-dashed inline-block" style={{ borderColor: '#f59e0b' }} /> daily mean, estimated
              </span>
            )}
          </div>
        </div>

        {/* Hourly reBAP profile */}
        {(profileData?.rows.length ?? 0) > 0 && (
          <RebalancingHourlyProfile rows={profileData!.rows} />
        )}

        {/* Year-on-Year monthly comparison */}
        {(monthlyData?.rows.length ?? 0) > 0 && (
          <ImbalanceYoYChart rows={monthlyData!.rows} />
        )}

        {/* Extreme reBAP events */}
        {daily.length > 0 && <ExtremeEvents daily={daily} />}

        {/* reBAP trend-deviation signal */}
        {signalData && <ImbalanceSignalSection data={signalData} />}

        {/* DA z-score vs RT reBAP cross-signal correlation */}
        {corrData && <RebapZscoreCorrelationSection data={corrData} />}

        {/* Battery oracle dispatch */}
        {dispatchData && <BatteryDispatchPanel hourly={dispatchData.hourly} summary={dispatchData.summary} />}

        {/* Methodology */}
        <div className="bg-card border border-border rounded-lg p-4 text-xs text-muted-foreground space-y-2">
          <p className="text-foreground font-medium text-xs">What is reBAP?</p>
          <p>
            reBAP (Regelenergie-Bilanzierungspreis) is the German TSO balancing settlement price,
            published at 15-minute resolution by Netztransparenz, the joint platform of the four
            German TSOs (50Hertz, Amprion, TenneT, TransnetBW). It represents the
            cost TSOs incur to balance the grid after renewable forecast errors and load deviations.
          </p>
          <p>
            High positive reBAP prices occur when the system is short (generation below load
            plus forecasts), meaning expensive fast-response capacity was dispatched.
            Negative prices reflect excess generation that had to be curtailed or exported at a loss.
          </p>
          <p>
            The signal below predicts whether the next day's reBAP will land above or below its
            own 5-day trailing mean (walk-forward OLS, D-1 gate-closure information only) from
            the DA wind forecast, reBAP's own recent persistence, and the system's NRV-Saldo
            imbalance relative to its own trend. Renewable forecast-error features were tested
            here originally but did not survive revalidation on real reBAP data and were dropped.
          </p>
        </div>
      </div>
    </div>
  )
}

// ---------------------------------------------------------------------------
// reBAP trend-deviation signal section
// ---------------------------------------------------------------------------

function SignalStatCard({ label, value, sub, highlight = false }: {
  label: string; value: string; sub?: string; highlight?: boolean
}) {
  return (
    <div className={`rounded-lg border p-3 ${highlight ? 'bg-cyan-400/5 border-cyan-400/20' : 'bg-card border-border'}`}>
      <div className="text-[10px] text-muted-foreground uppercase tracking-wide">{label}</div>
      <div className={`text-lg font-semibold mt-0.5 ${highlight ? 'text-cyan-400' : 'text-foreground'}`}>{value}</div>
      {sub && <div className="text-[10px] text-muted-foreground mt-0.5">{sub}</div>}
    </div>
  )
}

const COEF_LABELS: Record<string, string> = {
  wind_fc_d: 'Wind DA fc',
  rebap_dev_lag1: 'reBAP dev D-1',
  nrv_dev_lag1: 'NRV-Saldo dev D-1',
}

const COEF_DESCS: Record<string, string> = {
  wind_fc_d: 'High DA wind forecast → excess supply expected → below trend',
  rebap_dev_lag1: 'Yesterday above trend → mild persistence',
  nrv_dev_lag1: 'D-1 system imbalance vs its own 5-day trend',
}

function ImbalanceSignalSection({ data }: { data: RebapSignalResponse }) {
  const st = data.signal_today
  const coefEntries = Object.entries(data.coef) as [keyof typeof data.coef, typeof data.coef[keyof typeof data.coef]][]

  const chartData = data.equity_curve.map((p: RebapEquityPoint) => ({
    date: p.date,
    model: p.cum_net_pnl,
    naive: p.cum_naive_pnl,
  }))

  const fmtEur = (v: number) => `${v >= 0 ? '+' : ''}${v.toFixed(0)} €`
  const fmtSharpe = (v: number | null) => v != null ? v.toFixed(2) : '--'

  return (
    <div className="bg-card border border-border rounded-lg p-4 space-y-4">
      <div className="flex items-start justify-between gap-2">
        <div>
          <h2 className="text-sm font-semibold text-foreground">reBAP Trend-Deviation Signal</h2>
          <p className="text-xs text-muted-foreground mt-0.5">
            Walk-forward OLS predicting reBAP excess above its 5-day trend from D-1 wind
            forecast, reBAP persistence and system imbalance ({data.n_oos} OOS days,{' '}
            {data.cost_per_mwh} €/MWh round-trip cost)
          </p>
          <FrozenStamp asOf={data.as_of} builtAt={data.built_at} kind="signal" />
        </div>
        {st && (
          <div className={`text-xs font-medium px-2 py-1 rounded border shrink-0 ${
            st.direction === 'above-trend'
              ? 'bg-emerald-400/10 text-emerald-400 border-emerald-400/20'
              : 'bg-rose-400/10 text-rose-400 border-rose-400/20'
          }`}>
            {st.direction === 'above-trend' ? '▲ above trend' : '▼ below trend'}
          </div>
        )}
      </div>

      {/* Today's signal */}
      {st && (
        <div className="bg-muted/30 rounded-lg p-3 space-y-2">
          <div className="text-xs font-medium text-muted-foreground">Today's signal ({st.gen_date})</div>
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-xs">
            <div>
              <div className="text-muted-foreground">Predicted excess</div>
              <div className={`font-semibold ${st.pred_excess >= 0 ? 'text-emerald-400' : 'text-rose-400'}`}>
                {st.pred_excess >= 0 ? '+' : ''}{st.pred_excess.toFixed(1)} €/MWh
              </div>
              <div className="text-muted-foreground">vs roll5={st.rebap_roll5.toFixed(0)} €</div>
            </div>
            <div>
              <div className="text-muted-foreground">reBAP dev D-1</div>
              <div className={`font-semibold ${st.rebap_dev_lag1 < 0 ? 'text-amber-400' : 'text-sky-400'}`}>
                {st.rebap_dev_lag1 >= 0 ? '+' : ''}{st.rebap_dev_lag1.toFixed(1)} €
              </div>
              <div className="text-muted-foreground">{st.rebap_dev_lag1 < 0 ? 'below trend' : 'above trend'}</div>
            </div>
            <div>
              <div className="text-muted-foreground">NRV-Saldo dev D-1</div>
              <div className={`font-semibold ${st.nrv_dev_lag1 < 0 ? 'text-amber-400' : 'text-sky-400'}`}>
                {st.nrv_dev_lag1 >= 0 ? '+' : ''}{st.nrv_dev_lag1.toFixed(0)} MW
              </div>
              <div className="text-muted-foreground">{st.nrv_dev_lag1 < 0 ? 'more short than usual' : 'more long than usual'}</div>
            </div>
            <div>
              <div className="text-muted-foreground">Wind DA fc (D)</div>
              <div className="font-semibold text-foreground">{st.wind_fc_d.toFixed(1)} %</div>
              <div className="text-muted-foreground">of load</div>
            </div>
          </div>
        </div>
      )}

      {/* Stats grid - model and naive_excess are both booked on the excess, apples-to-apples */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
        <SignalStatCard
          label="Model Sharpe (net)"
          value={fmtSharpe(data.model.sharpe)}
          sub={`${fmtEur(data.model.cum_pnl)} cumulative`}
          highlight
        />
        <SignalStatCard
          label="Excess accuracy"
          value={`${data.accuracy_pct}%`}
          sub={`vs ${data.naive_accuracy_pct}% naive, ${data.weekday_accuracy_pct}% weekday alone`}
        />
        <SignalStatCard
          label="Naive Sharpe (excess)"
          value={fmtSharpe(data.naive_excess.sharpe)}
          sub="always predicts above-trend"
        />
        <SignalStatCard
          label="Max drawdown (net)"
          value={`${data.model.max_dd_eur.toFixed(0)} €`}
          sub="excess-signal strategy"
        />
      </div>

      {/* Weekday-only baseline: an offline head-to-head (quant/power-balancing/imbalance-compare,
          2026-11-01) found this signal does not reliably beat the calendar, so the page says so. */}
      <div className="text-[11px] text-muted-foreground bg-muted/20 border border-border/60 rounded px-3 py-2">
        Most of this accuracy is calendar. Predicting each day from its weekday alone, fitted on
        the same trailing 252-day window, scores {data.weekday_accuracy_pct}% on the same days, so
        the model's own contribution is the {(data.accuracy_pct - data.weekday_accuracy_pct).toFixed(1)}{' '}
        point gap above that. A paired block-bootstrap test in Nov 2026 could not separate that gap
        from zero at 95%.
      </div>

      {/* Issuability: measured by the forecast desk 2026-12-11 (forecast-desk/src/forecast_desk/rebap.py). */}
      <div className="text-[11px] text-muted-foreground bg-muted/20 border border-border/60 rounded px-3 py-2">
        This backtest cannot be traded as shown. Its D-1 inputs are not known at D-1: quality-assured
        reBAP is published 10-14 days after the day, and a complete NRV day about 9 hours after it
        ends. Rebuilt on what is known at a 09:35 issue (reBAP of D-17, NRV of D-3), the same model
        scores 58.3% against 63.1% for the weekday lookup (Brier 0.238 vs 0.229, 1,608 days), with a
        positive but smaller net P&amp;L (Sharpe 3.05, weak in 2023-24).
      </div>

      {/* structural_long is a different question ("is reBAP usually positive") from the
          excess-timing stats above and is deliberately not in that grid or the equity chart -
          mixing them reads as a comparison neither number is meant to support. */}
      <div className="text-[11px] text-muted-foreground bg-muted/20 border border-border/60 rounded px-3 py-2">
        For context, unconditionally holding reBAP long every day (a different, much simpler
        strategy - not a timing signal) would score Sharpe {fmtSharpe(data.structural_long.sharpe)}{' '}
        ({data.naive_pos_rate_pct}% of days positive at the level). It answers "is reBAP usually
        positive," not "is today above its own trend," so it is not a fair comparison to the
        excess-timing numbers above.
      </div>

      {/* Equity curve */}
      <div>
        <div className="text-xs text-muted-foreground mb-2">
          Cumulative P&L (net, excess basis, €/MWh notional) - model vs naive (always above-trend)
        </div>
        <ResponsiveContainer width="100%" height={180}>
          <LineChart data={chartData} margin={{ top: 2, right: 4, bottom: 0, left: 0 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
            <XAxis
              dataKey="date"
              tick={{ fontSize: 10, fill: '#64748b' }}
              tickFormatter={(v: string) => v.slice(0, 7)}
              interval="preserveStartEnd"
            />
            <YAxis tick={{ fontSize: 10, fill: '#64748b' }} width={50} tickFormatter={(v: number) => `${(v / 1000).toFixed(0)}k`} />
            <Tooltip
              contentStyle={{ background: '#0f1117', border: '1px solid #1e293b', fontSize: 11 }}
              formatter={(v: unknown, name: unknown) => [`${Number(v).toFixed(0)} €`, name === 'model' ? 'Model (excess signal)' : 'Naive (always above-trend)']}
              labelFormatter={(l: unknown) => String(l)}
            />
            <Line type="monotone" dataKey="model" stroke="#34d399" strokeWidth={1.5} dot={false} name="model" />
            <Line type="monotone" dataKey="naive" stroke="#94a3b8" strokeWidth={1} dot={false} strokeDasharray="4 2" name="naive" />
          </LineChart>
        </ResponsiveContainer>
        <div className="flex items-center gap-4 mt-1 text-xs text-muted-foreground">
          <span className="flex items-center gap-1">
            <span className="w-4 border-t-2 border-emerald-400 inline-block" /> model (excess signal)
          </span>
          <span className="flex items-center gap-1">
            <span className="w-4 border-t border-slate-400 border-dashed inline-block" /> naive (always above-trend)
          </span>
        </div>
      </div>

      {/* Coefficient table */}
      <div>
        <div className="text-xs text-muted-foreground mb-2">Walk-forward OLS coefficient stability</div>
        <div className="space-y-1">
          {coefEntries.map(([key, c]) => {
            const maxAbsMean = Math.max(...coefEntries.map(([, v]) => Math.abs(v.mean)))
            const barWidth = maxAbsMean > 0 ? Math.abs(c.mean) / maxAbsMean * 100 : 0
            const isNeg = c.mean < 0
            return (
              <div key={key} className="grid grid-cols-[120px_1fr_80px] gap-2 items-center text-xs">
                <div className="text-muted-foreground truncate">{COEF_LABELS[key] ?? key}</div>
                <div className="relative h-3 bg-muted/30 rounded overflow-hidden">
                  <div
                    className={`absolute top-0 h-full rounded ${isNeg ? 'bg-rose-400/50 right-1/2' : 'bg-sky-400/50 left-1/2'}`}
                    style={{ width: `${barWidth / 2}%` }}
                  />
                </div>
                <div className={`text-right font-mono ${isNeg ? 'text-rose-400' : 'text-sky-400'}`}>
                  {c.mean >= 0 ? '+' : ''}{c.mean.toFixed(2)}
                  {c.cv != null && <span className="text-muted-foreground ml-1">cv={c.cv.toFixed(2)}</span>}
                </div>
              </div>
            )
          })}
        </div>
        <div className="mt-2 space-y-0.5">
          {coefEntries.map(([key]) => (
            <div key={key} className="text-[10px] text-muted-foreground">
              <span className="text-foreground/50">{COEF_LABELS[key]}:</span> {COEF_DESCS[key]}
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}

function RebapZscoreCorrelationSection({ data }: { data: RebapZscoreCorrelationResponse }) {
  const rColor = (r: number) => (r >= 0.5 ? '#4ade80' : r >= 0.3 ? '#86efac' : r >= 0 ? '#64748b' : '#f87171')
  const recentCorr = data.rolling.length > 0 ? data.rolling[data.rolling.length - 1].corr : null

  return (
    <div className="bg-card border border-border rounded-lg p-4">
      <div className="flex items-center gap-3 mb-3">
        <h2 className="text-sm font-semibold text-foreground">DA Fair-Value Signal vs RT reBAP</h2>
        <span className="text-xs text-muted-foreground">
          Cross-market linkage: do DA overpricing episodes predict elevated reBAP?
        </span>
      </div>
      <FrozenStamp asOf={data.as_of} builtAt={data.built_at} kind="research" />

      {/* Headline stats */}
      <div className="flex flex-wrap gap-4 mb-4">
        <div className="flex flex-col">
          <span className="text-xs text-muted-foreground">Pearson r</span>
          <span className="text-sm font-semibold" style={{ color: rColor(data.pearson_r) }}>
            {data.pearson_r.toFixed(3)}
          </span>
        </div>
        <div className="flex flex-col">
          <span className="text-xs text-muted-foreground">Spearman r</span>
          <span className="text-sm font-semibold" style={{ color: rColor(data.spearman_r) }}>
            {data.spearman_r.toFixed(3)}
          </span>
        </div>
        {recentCorr != null && (
          <div className="flex flex-col">
            <span className="text-xs text-muted-foreground">Rolling {data.corr_window}d (latest)</span>
            <span className="text-sm font-semibold" style={{ color: rColor(recentCorr) }}>
              {recentCorr.toFixed(3)}
            </span>
          </div>
        )}
        <div className="flex flex-col">
          <span className="text-xs text-muted-foreground">Paired obs</span>
          <span className="text-sm font-semibold text-foreground">{data.n}</span>
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4 mb-4">
        {/* Dose-response bar chart */}
        <div>
          <p className="text-xs text-muted-foreground mb-2">Mean reBAP by z-score quintile (DE-LU)</p>
          <ResponsiveContainer width="100%" height={160}>
            <BarChart data={data.dose_response} margin={{ top: 4, right: 8, left: 0, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#374151" />
              <XAxis dataKey="bucket" tick={{ fontSize: 10, fill: '#94a3b8' }} />
              <YAxis tick={{ fontSize: 10, fill: '#94a3b8' }} unit=" €" />
              <Tooltip
                contentStyle={{ background: '#1e293b', border: '1px solid #334155', fontSize: 12 }}
                formatter={(v: unknown) => [`${Number(v).toFixed(1)} EUR/MWh`, 'Mean reBAP']}
                labelFormatter={(l: unknown) => `z-score bucket: ${l}`}
              />
              <Bar dataKey="mean_rebap" radius={[3, 3, 0, 0]}>
                {data.dose_response.map((_: RebapZscoreDoseBucket, i: number) => (
                  <Cell key={i} fill={`hsl(${140 - i * 20}, 60%, 55%)`} />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>

        {/* Rolling 60d correlation */}
        <div>
          <p className="text-xs text-muted-foreground mb-2">{data.corr_window}-day rolling Pearson r</p>
          <ResponsiveContainer width="100%" height={160}>
            <LineChart data={data.rolling} margin={{ top: 4, right: 8, left: 0, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#374151" />
              <XAxis
                dataKey="date"
                tick={{ fontSize: 10, fill: '#94a3b8' }}
                tickFormatter={(d: string) => d.slice(0, 7)}
                interval={Math.floor(data.rolling.length / 8)}
              />
              <YAxis domain={[-1, 1]} tick={{ fontSize: 10, fill: '#94a3b8' }} />
              <ReferenceLine y={0} stroke="#475569" strokeDasharray="3 3" />
              <Tooltip
                contentStyle={{ background: '#1e293b', border: '1px solid #334155', fontSize: 12 }}
                formatter={(v: unknown) => [Number(v).toFixed(3), `${data.corr_window}d corr`]}
              />
              <Line
                type="monotone"
                dataKey="corr"
                stroke="#60a5fa"
                dot={false}
                strokeWidth={1.5}
              />
            </LineChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* Scatter plot */}
      <div className="mb-4">
        <p className="text-xs text-muted-foreground mb-2">Scatter: DA z-score vs daily mean reBAP (last 2yr)</p>
        <ResponsiveContainer width="100%" height={180}>
          <ScatterChart margin={{ top: 4, right: 8, left: 0, bottom: 0 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="#374151" />
            <XAxis
              type="number"
              dataKey="zscore"
              name="z-score"
              tick={{ fontSize: 10, fill: '#94a3b8' }}
              label={{ value: 'DA z-score', position: 'insideBottom', offset: -4, fontSize: 10, fill: '#94a3b8' }}
            />
            <YAxis
              type="number"
              dataKey="rebap"
              name="reBAP"
              tick={{ fontSize: 10, fill: '#94a3b8' }}
              label={{ value: 'reBAP (EUR/MWh)', angle: -90, position: 'insideLeft', fontSize: 10, fill: '#94a3b8' }}
            />
            <Tooltip
              contentStyle={{ background: '#1e293b', border: '1px solid #334155', fontSize: 12 }}
              formatter={(v: unknown, name: unknown) => [
                name === 'zscore' ? Number(v).toFixed(2) : `${Number(v).toFixed(1)} EUR/MWh`,
                name === 'zscore' ? 'DA z-score' : 'reBAP',
              ]}
            />
            <Scatter data={data.scatter as RebapZscoreScatterPoint[]} fill="#60a5fa" opacity={0.4} />
          </ScatterChart>
        </ResponsiveContainer>
      </div>

      <p className="text-xs text-muted-foreground leading-relaxed">
        The DE-LU fundamental z-score (OOS nonlinear OLS residual, walk-forward) and the German
        daily mean reBAP share a common driver: renewable output shortfall. When DA power is above
        fundamental fair value (high positive z), the shortfall was already priced in at gate closure;
        the RT market (reBAP) confirms it. The dose-response shows the mean reBAP rises from Q1
        ({data.dose_response[0]?.mean_rebap?.toFixed(0) ?? '?'} EUR/MWh at z {data.dose_response[0]?.z_hi?.toFixed(2)})
        to Q5 ({data.dose_response[data.dose_response.length - 1]?.mean_rebap?.toFixed(0) ?? '?'} EUR/MWh
        at z &gt; {data.dose_response[data.dose_response.length - 2]?.z_hi?.toFixed(2)}) - a{' '}
        {data.dose_response.length > 1
          ? (data.dose_response[data.dose_response.length - 1].mean_rebap - data.dose_response[0].mean_rebap).toFixed(0)
          : '?'}{' '}
        EUR/MWh differential. The rolling correlation spikes during systematic stress events (nuclear
        heat waves, prolonged wind droughts) when both markets are driven by the same sustained supply
        shortfall.
      </p>
    </div>
  )
}

const MONTH_SHORT = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec']
const YOY_COLORS: Record<number, string> = { 2024: '#64748b', 2025: '#38bdf8', 2026: '#4ade80' }

function ImbalanceYoYChart({ rows }: { rows: ImbalanceMonthlyRow[] }) {
  const years = [...new Set(rows.map((r) => r.year))].sort()

  // Build pivot: month -> { year -> avg_eur }
  const byMonth = useMemo(() => {
    const m: Record<number, Record<number, number | null>> = {}
    for (const r of rows) {
      if (!m[r.month]) m[r.month] = {}
      m[r.month][r.year] = r.avg_eur
    }
    return m
  }, [rows])

  const chartData = Array.from({ length: 12 }, (_, i) => {
    const mo = i + 1
    const entry: Record<string, string | number | null> = { month: MONTH_SHORT[i] }
    for (const yr of years) {
      entry[String(yr)] = byMonth[mo]?.[yr] ?? null
    }
    return entry
  })

  return (
    <div className="bg-card border border-border rounded-lg p-4">
      <div className="flex items-center gap-4 mb-3">
        <h2 className="text-sm font-semibold text-foreground">Monthly avg reBAP - year on year (€/MWh)</h2>
        <div className="flex items-center gap-3 ml-auto text-xs text-muted-foreground">
          {years.map((yr) => (
            <span key={yr} className="flex items-center gap-1">
              <span className="inline-block w-3 h-3 rounded-sm" style={{ background: YOY_COLORS[yr] ?? '#94a3b8' }} />
              {yr}
            </span>
          ))}
        </div>
      </div>
      <ResponsiveContainer width="100%" height={220}>
        <BarChart data={chartData} margin={{ top: 4, right: 8, bottom: 4, left: 0 }} barCategoryGap="20%" barGap={2}>
          <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" vertical={false} />
          <XAxis dataKey="month" tick={{ fontSize: 10, fill: '#64748b' }} tickLine={false} />
          <YAxis
            tick={{ fontSize: 10, fill: '#64748b' }}
            tickLine={false}
            axisLine={false}
            width={36}
            tickFormatter={(v) => `${v as number}`}
          />
          <Tooltip
            contentStyle={{ background: '#0f1117', border: '1px solid #1e293b', fontSize: 11 }}
            formatter={(v: unknown, name: string | number | undefined) => [
              v != null ? `${(v as number).toFixed(1)} €/MWh` : '--',
              name != null ? String(name) : '',
            ]}
          />
          <ReferenceLine y={0} stroke="#475569" strokeDasharray="2 2" />
          {years.map((yr) => (
            <Bar key={yr} dataKey={String(yr)} fill={YOY_COLORS[yr] ?? '#94a3b8'} radius={[2, 2, 0, 0]} />
          ))}
        </BarChart>
      </ResponsiveContainer>
      <p className="text-xs text-muted-foreground mt-1">
        Monthly mean reBAP price. Current year is partial (YTD average). Higher = tighter balancing markets.
      </p>
    </div>
  )
}

function ExtremeEvents({ daily }: { daily: ImbalanceDailyPoint[] }) {
  const top = useMemo(() => {
    return [...daily]
      .filter((d) => d.max_eur != null)
      .sort((a, b) => (b.max_eur ?? 0) - (a.max_eur ?? 0))
      .slice(0, 10)
  }, [daily])

  if (top.length === 0) return null

  const fmtEur = (v: number | null) => (v != null ? `${v.toFixed(0)} €` : '--')

  return (
    <div className="bg-card border border-border rounded-lg p-4">
      <h2 className="text-sm font-semibold text-foreground mb-3">Top 10 extreme reBAP days (by intraday max)</h2>
      <div className="overflow-x-auto">
        <table className="w-full text-xs">
          <thead>
            <tr className="border-b border-border">
              <th className="text-left py-1.5 font-normal text-muted-foreground">Date</th>
              <th className="text-right py-1.5 font-normal text-muted-foreground">Daily mean</th>
              <th className="text-right py-1.5 font-normal text-muted-foreground">Intraday max</th>
              <th className="text-left py-1.5 font-normal text-muted-foreground pl-3">Severity</th>
            </tr>
          </thead>
          <tbody>
            {top.map((d, i) => {
              const max = d.max_eur ?? 0
              const color = max >= 500 ? '#f87171' : max >= 300 ? '#f59e0b' : '#94a3b8'
              const barW = Math.round((max / (top[0].max_eur ?? 1)) * 100)
              return (
                <tr key={d.price_date} className="border-b border-border/40">
                  <td className="py-1.5 font-mono text-foreground">
                    {i === 0 && <span className="text-[10px] text-red-400 mr-1">max</span>}
                    {d.price_date}
                  </td>
                  <td className="py-1.5 text-right text-muted-foreground">{fmtEur(d.mean_eur)}/MWh</td>
                  <td className="py-1.5 text-right font-semibold" style={{ color }}>{fmtEur(d.max_eur)}/MWh</td>
                  <td className="py-1.5 pl-3">
                    <div className="h-2 rounded-sm" style={{ width: `${barW}%`, background: color, maxWidth: 80, minWidth: 4 }} />
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
      <p className="text-[10px] text-muted-foreground mt-2">Based on 2-year daily history. Max = highest single 15-min interval in the day.</p>
    </div>
  )
}

function BatteryDispatchPanel({
  hourly,
  summary,
}: {
  hourly: BatteryHourlyPoint[]
  summary: NonNullable<ReturnType<typeof api.imbalanceDispatch> extends Promise<infer T> ? T : never>['summary']
}) {
  const chartData = useMemo(() => {
    const step = Math.max(1, Math.floor(hourly.length / 400))
    return hourly
      .filter((_, i) => i % step === 0 || i === hourly.length - 1)
      .map((p) => {
        const d = new Date(p.ts)
        const label = `${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')} ${String(d.getHours()).padStart(2, '0')}h`
        return {
          label,
          rebap: p.rebap_price,
          pnl: p.cumulative_pnl_eur,
          charge: (p.charge_mw ?? 0) > 0.01 ? p.rebap_price : null,
          discharge: (p.discharge_mw ?? 0) > 0.01 ? p.rebap_price : null,
        }
      })
  }, [hourly])

  const s = summary
  const fmtEur = (v: number | null | undefined) => (v != null ? `${v.toFixed(0)} €` : '--')
  const fmtRate = (v: number | null | undefined) => (v != null ? `${v.toFixed(1)} €/MWh` : '--')

  return (
    <div className="bg-card border border-border rounded-lg p-4 space-y-4">
      <div className="flex items-baseline gap-2">
        <h2 className="text-sm font-medium text-foreground">Battery Oracle P&amp;L</h2>
        <span className="text-xs text-muted-foreground">1 MW / 2 MWh, trailing {s?.trailing_days ?? 30} days</span>
      </div>

      {(s?.days_failed ?? 0) > 0 && (
        <p className="text-xs text-amber-400">
          {s?.days_failed} day(s) in the window could not be solved and are left out (not counted as zero).
        </p>
      )}

      {/* Summary stats */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
        <SummaryCard label="Total P&L" value={fmtEur(s?.total_pnl_eur)} color="#34d399" />
        <SummaryCard label="Avg spread" value={fmtRate(s?.avg_spread_captured_eur)} />
        <SummaryCard label="Avg buy" value={fmtRate(s?.avg_buy_price_eur)} color="#60a5fa" />
        <SummaryCard label="Avg sell" value={fmtRate(s?.avg_sell_price_eur)} color="#f59e0b" />
      </div>

      {/* reBAP + charge/discharge markers */}
      <div>
        <p className="text-xs text-muted-foreground mb-2">reBAP price with charge (blue) / discharge (amber) events</p>
        <ResponsiveContainer width="100%" height={160}>
          <ComposedChart data={chartData} margin={{ top: 4, right: 4, bottom: 4, left: 0 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
            <XAxis
              dataKey="label"
              tick={{ fontSize: 8, fill: '#64748b' }}
              tickLine={false}
              interval={Math.floor(chartData.length / 8)}
            />
            <YAxis
              tick={{ fontSize: 9, fill: '#64748b' }}
              tickLine={false}
              width={40}
              tickFormatter={(v) => `${v}`}
            />
            <ReferenceLine y={0} stroke="#4b5563" strokeDasharray="3 2" />
            <Tooltip
              contentStyle={{ background: '#0f1117', border: '1px solid #1e293b', fontSize: 10 }}
              formatter={(v, name) => {
                const n = typeof v === 'number' ? v : null
                const label = name === 'rebap' ? 'reBAP' : name === 'charge' ? 'Charge' : 'Discharge'
                return n != null ? [`${n.toFixed(1)} €/MWh`, label] : ['--', label]
              }}
            />
            <Line
              type="monotone"
              dataKey="rebap"
              stroke="#06b6d4"
              strokeWidth={1}
              dot={false}
              name="rebap"
            />
            <Scatter dataKey="charge" fill="#60a5fa" name="charge" shape="circle" />
            <Scatter dataKey="discharge" fill="#f59e0b" name="discharge" shape="circle" />
          </ComposedChart>
        </ResponsiveContainer>
      </div>

      {/* Cumulative P&L line */}
      <div>
        <p className="text-xs text-muted-foreground mb-2">Cumulative oracle P&L (EUR)</p>
        <ResponsiveContainer width="100%" height={120}>
          <LineChart data={chartData} margin={{ top: 4, right: 4, bottom: 4, left: 0 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
            <XAxis
              dataKey="label"
              tick={{ fontSize: 8, fill: '#64748b' }}
              tickLine={false}
              interval={Math.floor(chartData.length / 8)}
            />
            <YAxis
              tick={{ fontSize: 9, fill: '#64748b' }}
              tickLine={false}
              width={48}
              tickFormatter={(v) => `${v}`}
            />
            <ReferenceLine y={0} stroke="#4b5563" strokeDasharray="3 2" />
            <Tooltip
              contentStyle={{ background: '#0f1117', border: '1px solid #1e293b', fontSize: 10 }}
              formatter={(v) => {
                const n = typeof v === 'number' ? v : null
                return n != null ? [`${n.toFixed(0)} €`, 'Cum P&L'] : ['--', 'Cum P&L']
              }}
            />
            <Line
              type="monotone"
              dataKey="pnl"
              stroke="#34d399"
              strokeWidth={1.5}
              dot={false}
              name="pnl"
            />
          </LineChart>
        </ResponsiveContainer>
      </div>

      <p className="text-xs text-muted-foreground">
        Oracle dispatch: perfect foresight of hourly reBAP prices. Degradation cost 28 EUR/MWh discharged, 1.5 cycles/day cap; one LP per local (Berlin) delivery day.
        Upper bound on achievable P&L - actual forecast-based dispatch captures less.
      </p>
    </div>
  )
}

function SummaryCard({ label, value, color }: { label: string; value: string; color?: string }) {
  return (
    <div className="bg-secondary rounded p-3">
      <p className="text-xs text-muted-foreground">{label}</p>
      <p className="text-base font-medium mt-0.5" style={color ? { color } : {}}>
        {value}
      </p>
    </div>
  )
}

function NowCard({ label, value, highlight }: { label: string; value: string; highlight?: boolean }) {
  return (
    <div className="bg-card border border-border rounded-lg p-3">
      <p className="text-xs text-muted-foreground">{label}</p>
      <p className={`text-lg font-medium mt-0.5 ${highlight ? 'text-cyan-400' : 'text-foreground'}`}>
        {value}
      </p>
    </div>
  )
}

function Placeholder({ text = 'Loading...' }: { text?: string }) {
  return (
    <div className="flex items-center justify-center h-24 text-muted-foreground text-xs">{text}</div>
  )
}

function buildRecentChart(recent: ImbalanceRecentPoint[]) {
  return recent.map((p) => {
    const ms = parseUtc(p.ts)
    const label = `${deliveryTime(ms).day.slice(5)} ${clockLabel(ms)}`
    return { label, rebap: p.rebap_eur_mwh }
  })
}

function buildDailyChart(daily: ImbalanceDailyPoint[], w: Window) {
  const cutoff = cutoffDays(w)
  const sliced = daily.slice(Math.max(0, daily.length - cutoff))
  return sliced.map((p) => ({
    price_date: p.price_date,
    mean: p.mean_eur,
    min: p.min_eur,
    max: p.max_eur,
  }))
}

function RebalancingHourlyProfile({ rows }: { rows: ImbalanceHourlyPoint[] }) {
  const data = rows.map((r) => ({
    h: `${r.hour.toString().padStart(2, '0')}h`,
    avg: r.avg_eur,
    p25: r.p25_eur,
    p75: r.p75_eur,
    neg: r.neg_pct,
  }))

  // Color by avg: negative/near-zero = purple, low = green, mid = amber, high = red
  const color = (avg: number | null) => {
    if (avg == null) return '#475569'
    if (avg < 0) return '#7c3aed'
    if (avg < 40) return '#16a34a'
    if (avg < 80) return '#d97706'
    if (avg < 130) return '#dc2626'
    return '#9f1239'
  }

  return (
    <div className="bg-card border border-border rounded-lg p-4">
      <p className="text-xs text-muted-foreground mb-1">
        reBAP hourly profile - 90-day avg by CET hour (avg/IQR + negative price %)
      </p>
      <ResponsiveContainer width="100%" height={160}>
        <ComposedChart data={data} margin={{ top: 4, right: 42, bottom: 2, left: 0 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
          <XAxis dataKey="h" tick={{ fontSize: 9, fill: '#64748b' }} tickLine={false} interval={1} />
          <YAxis
            tick={{ fontSize: 9, fill: '#64748b' }}
            tickLine={false}
            width={38}
            tickFormatter={(v) => `${v}`}
          />
          <YAxis
            yAxisId="neg"
            orientation="right"
            tick={{ fontSize: 9, fill: '#f87171' }}
            tickLine={false}
            width={36}
            tickFormatter={(v) => `${v}%`}
            domain={[0, 100]}
          />
          <Tooltip
            contentStyle={{ background: '#0f1117', border: '1px solid #1e293b', fontSize: 10 }}
            formatter={(v: unknown, name: unknown) => {
              const n = typeof v === 'number' ? v : null
              if (name === 'neg') return n != null ? [`${n.toFixed(1)}%`, 'Neg price'] : ['--', 'Neg price']
              if (name === 'avg') return n != null ? [`${n.toFixed(1)} €/MWh`, 'Avg reBAP'] : ['--', 'Avg']
              return n != null ? [`${n.toFixed(1)} €/MWh`, String(name)] : ['--', String(name)]
            }}
          />
          <ReferenceLine y={0} stroke="#475569" strokeDasharray="2 2" strokeWidth={1} />
          {/* IQR band */}
          <Area type="monotone" dataKey="p75" stroke="none" fill="#06b6d4" fillOpacity={0.1} legendType="none" />
          <Area type="monotone" dataKey="p25" stroke="none" fill="#0f1117" fillOpacity={1} legendType="none" />
          {/* Avg line with colored dots */}
          <Line
            type="monotone"
            dataKey="avg"
            stroke="#06b6d4"
            strokeWidth={1.5}
            dot={(props) => {
              const { cx, cy, payload } = props as { cx: number; cy: number; payload: typeof data[0] }
              return <circle key={`dot-${payload.h}`} cx={cx} cy={cy} r={3} fill={color(payload.avg)} />
            }}
            name="avg"
          />
          {/* Negative % bars on right axis */}
          <Bar yAxisId="neg" dataKey="neg" name="neg" opacity={0.35}>
            {data.map((d) => (
              <Cell key={d.h} fill="#f87171" />
            ))}
          </Bar>
        </ComposedChart>
      </ResponsiveContainer>
      <div className="flex items-center gap-4 mt-1 text-xs text-muted-foreground">
        <span className="flex items-center gap-1">
          <span className="w-4 border-t border-cyan-400/30 bg-cyan-400/10 h-3 inline-block rounded-sm" /> IQR band
        </span>
        <span className="flex items-center gap-1">
          <span className="w-4 border-t-2 border-cyan-400 inline-block" /> avg reBAP
        </span>
        <span className="flex items-center gap-1">
          <span className="w-3 h-2 bg-red-400/35 inline-block rounded-sm" /> neg price %
        </span>
      </div>
    </div>
  )
}
