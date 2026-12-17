import { createFileRoute } from '@tanstack/react-router'
import { useQuery } from '@tanstack/react-query'
import { useMemo, useState } from 'react'
import {
  BarChart,
  Bar,
  ComposedChart,
  LineChart,
  Line,
  ScatterChart,
  Scatter,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  ResponsiveContainer,
  ReferenceLine,
  Cell,
  Area,
} from 'recharts'
import { api, type PricesDailyPoint, type PriceRegimePoint, type TtfCurvePoint, type TtfSeasonalMonth, type TtfCurveSnapshotRow, type PowerMonthlyCell, type PowerMonthlyResponse, type StorageTtfFundamentalResponse, type FuelSwitchingEuaResponse, type FuelSwitchingEuaPoint, type LngArbResponse, type LngArbPoint, type EuaSeasonalityResponse, type EuaMonthlySeasonalPoint, type UsStorageResponse, type UsStorageRegionPoint, type TtfWinterPremiumResponse, type TtfWinterPremiumYear } from '@/lib/api'
import { StaleBanner } from '@/components/StaleBanner'
import { transatlanticStorageText } from '@/lib/usStorage'
import { cutoffDate, latestNonNull, type DateWindow } from '@/lib/utils'

export const Route = createFileRoute('/prices')({
  component: PricesDashboard,
})

type Window = DateWindow
const WINDOWS: Window[] = ['1Y', '2Y', '5Y', 'ALL']

const latest = (rows: PricesDailyPoint[], key: keyof PricesDailyPoint) => latestNonNull(rows, key)

function yearAgo(rows: PricesDailyPoint[], key: keyof PricesDailyPoint): number | null {
  if (!rows.length) return null
  const latestDate = new Date(rows[rows.length - 1].price_date)
  const target = new Date(latestDate)
  target.setFullYear(target.getFullYear() - 1)
  const targetMs = target.getTime()
  let best: PricesDailyPoint | null = null
  let bestDelta = Infinity
  for (const r of rows) {
    const v = r[key]
    if (v == null) continue
    const delta = Math.abs(new Date(r.price_date).getTime() - targetMs)
    if (delta < bestDelta) { bestDelta = delta; best = r }
  }
  const v = best ? best[key] : null
  return typeof v === 'number' ? v : null
}

const SERIES = [
  { key: 'ttf_eur_mwh',  label: 'TTF (€/MWh)',       color: '#60a5fa', unit: '€/MWh'   },
  { key: 'nbp_eur_mwh',  label: 'NBP (€/MWh)',        color: '#a78bfa', unit: '€/MWh'   },
  { key: 'eua_eur_t',    label: 'EUA (€/tCO2)',       color: '#34d399', unit: '€/t'     },
  { key: 'coal_usd_t',   label: 'Coal ($/t)',          color: '#f59e0b', unit: '$/t'     },
  { key: 'hh_usd_mmbtu', label: 'Henry Hub ($/MMBtu)', color: '#f87171', unit: '$/MMBtu' },
] as const

type SeriesKey = (typeof SERIES)[number]['key']

// Pearson correlation between two arrays of equal length (no nulls)
function pearson(xs: number[], ys: number[]): number {
  const n = xs.length
  if (n < 5) return NaN
  const mx = xs.reduce((a, b) => a + b, 0) / n
  const my = ys.reduce((a, b) => a + b, 0) / n
  let num = 0, dx2 = 0, dy2 = 0
  for (let i = 0; i < n; i++) {
    const dx = xs[i] - mx, dy = ys[i] - my
    num += dx * dy; dx2 += dx * dx; dy2 += dy * dy
  }
  return dx2 === 0 || dy2 === 0 ? 0 : num / Math.sqrt(dx2 * dy2)
}

function correlationColor(r: number): string {
  if (isNaN(r)) return '#374151'
  if (r > 0.7)  return '#15803d'
  if (r > 0.4)  return '#65a30d'
  if (r > 0.1)  return '#4b5563'
  if (r > -0.1) return '#4b5563'
  if (r > -0.4) return '#b45309'
  if (r > -0.7) return '#d97706'
  return '#b91c1c'
}

function computeIndexed(
  rows: (PricesDailyPoint & { label: string })[],
): (PricesDailyPoint & { label: string })[] {
  const bases: Partial<Record<SeriesKey, number>> = {}
  for (const row of rows) {
    for (const { key } of SERIES) {
      if (bases[key] == null) {
        const v = row[key as keyof PricesDailyPoint]
        if (v != null && (v as number) !== 0) bases[key] = v as number
      }
    }
    if (SERIES.every(({ key }) => bases[key] != null)) break
  }
  return rows.map((row) => {
    const out: PricesDailyPoint & { label: string } = { ...row }
    for (const { key } of SERIES) {
      const base = bases[key]
      const v = row[key as keyof PricesDailyPoint]
      if (base != null && v != null) {
        ;(out as unknown as Record<string, unknown>)[key] = ((v as number) / base) * 100
      }
    }
    return out
  })
}

function PricesTooltip({
  active,
  payload,
  label,
  indexed,
}: {
  active?: boolean
  payload?: { dataKey: string; value: number }[]
  label?: string
  indexed: boolean
}) {
  if (!active || !payload?.length) return null
  return (
    <div className="bg-card border border-border rounded px-3 py-2 text-xs shadow-lg">
      <p className="text-muted-foreground mb-1">{label}</p>
      {SERIES.map(({ key, label: name, color, unit }) => {
        const entry = payload.find((p) => p.dataKey === key)
        if (!entry || entry.value == null) return null
        const val = entry.value
        return (
          <p key={key} style={{ color }}>
            {name}: {indexed ? `${val.toFixed(1)} (idx)` : `${val.toFixed(2)} ${unit}`}
          </p>
        )
      })}
    </div>
  )
}

function PricesChart({
  rows,
  window: w,
  indexed,
}: {
  rows: PricesDailyPoint[]
  window: Window
  indexed: boolean
}) {
  const cutoff = cutoffDate(w)
  const data = useMemo(() => {
    const filtered = cutoff ? rows.filter((r) => r.price_date >= cutoff) : rows
    const step = Math.max(1, Math.floor(filtered.length / 500))
    const sampled = filtered
      .filter((_, i) => i % step === 0 || i === filtered.length - 1)
      .map((r) => ({ ...r, label: r.price_date.slice(0, 10) }))
    return indexed ? computeIndexed(sampled) : sampled
  }, [rows, cutoff, indexed])

  return (
    <ResponsiveContainer width="100%" height={340}>
      <LineChart data={data} margin={{ top: 8, right: 16, bottom: 0, left: 0 }}>
        <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
        <XAxis
          dataKey="label"
          tick={{ fontSize: 10, fill: '#64748b' }}
          tickLine={false}
          interval="preserveStartEnd"
        />
        <YAxis
          tick={{ fontSize: 10, fill: '#64748b' }}
          tickLine={false}
          axisLine={false}
          label={
            indexed
              ? { value: 'Indexed (base=100)', angle: -90, position: 'insideLeft', offset: 12, style: { fontSize: 9, fill: '#64748b' } }
              : undefined
          }
          width={indexed ? 52 : 36}
        />
        <Tooltip content={<PricesTooltip indexed={indexed} />} />
        {indexed && <ReferenceLine y={100} stroke="#475569" strokeDasharray="4 2" />}
        <Legend wrapperStyle={{ fontSize: 11, paddingTop: 8 }} />
        {SERIES.map(({ key, label, color }) => (
          <Line
            key={key}
            dataKey={key}
            name={label}
            stroke={color}
            dot={false}
            strokeWidth={1.5}
            connectNulls
          />
        ))}
      </LineChart>
    </ResponsiveContainer>
  )
}

// Rolling 90d Pearson correlations among TTF, NBP, EUA, Coal
function CorrelationMatrix({ rows }: { rows: PricesDailyPoint[] }) {
  const pairs = useMemo(() => {
    const recent = rows.slice(-90)
    const valid = recent.filter(
      (r) => r.ttf_eur_mwh != null && r.nbp_eur_mwh != null && r.eua_eur_t != null && r.coal_usd_t != null,
    )
    const xs  = valid.map((r) => r.ttf_eur_mwh as number)
    const nbp = valid.map((r) => r.nbp_eur_mwh as number)
    const ys  = valid.map((r) => r.eua_eur_t as number)
    const zs  = valid.map((r) => r.coal_usd_t as number)
    return [
      { label: 'TTF / NBP',  r: pearson(xs, nbp) },
      { label: 'TTF / EUA',  r: pearson(xs, ys) },
      { label: 'TTF / Coal', r: pearson(xs, zs) },
      { label: 'NBP / EUA',  r: pearson(nbp, ys) },
      { label: 'NBP / Coal', r: pearson(nbp, zs) },
      { label: 'EUA / Coal', r: pearson(ys, zs) },
    ]
  }, [rows])

  return (
    <div className="bg-card border border-border rounded-lg p-4">
      <h2 className="text-sm font-semibold text-foreground mb-3">90-day rolling correlation</h2>
      <div className="grid grid-cols-3 gap-3">
        {pairs.map(({ label, r }) => {
          const color = correlationColor(r)
          return (
            <div key={label} className="bg-secondary rounded p-3 text-center">
              <p className="text-xs text-muted-foreground mb-1">{label}</p>
              <p className="text-xl font-semibold" style={{ color }}>
                {isNaN(r) ? '--' : r.toFixed(2)}
              </p>
            </div>
          )
        })}
      </div>
      <p className="text-xs text-muted-foreground mt-2">Green = co-move, red = diverge, based on last 90 trading days</p>
    </div>
  )
}

// TTF vs EUA scatter, last 365 days, colored by year
function TtfEuaScatter({ rows }: { rows: PricesDailyPoint[] }) {
  const { byYear, years } = useMemo(() => {
    const cutStr = cutoffDate('1Y')
    const valid = rows.filter((r) => (cutStr == null || r.price_date >= cutStr) && r.ttf_eur_mwh != null && r.eua_eur_t != null)
    const yMap = new Map<number, { ttf: number; eua: number }[]>()
    for (const r of valid) {
      const y = parseInt(r.price_date.slice(0, 4))
      if (!yMap.has(y)) yMap.set(y, [])
      yMap.get(y)!.push({ ttf: r.ttf_eur_mwh as number, eua: r.eua_eur_t as number })
    }
    const sortedYears = Array.from(yMap.keys()).sort()
    return { byYear: yMap, years: sortedYears }
  }, [rows])

  const YEAR_COLORS = ['#60a5fa', '#34d399', '#f59e0b', '#f87171', '#a78bfa']

  if (years.length === 0) return null

  return (
    <div className="bg-card border border-border rounded-lg p-4">
      <h2 className="text-sm font-semibold text-foreground mb-3">TTF vs EUA scatter (trailing 12 months)</h2>
      <ResponsiveContainer width="100%" height={260}>
        <ScatterChart margin={{ top: 8, right: 16, bottom: 8, left: 0 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
          <XAxis
            dataKey="ttf"
            name="TTF"
            unit=" €/MWh"
            tick={{ fontSize: 10, fill: '#64748b' }}
            tickLine={false}
            label={{ value: 'TTF (€/MWh)', position: 'insideBottom', offset: -4, style: { fontSize: 10, fill: '#64748b' } }}
          />
          <YAxis
            dataKey="eua"
            name="EUA"
            unit=" €/t"
            tick={{ fontSize: 10, fill: '#64748b' }}
            tickLine={false}
            width={40}
            label={{ value: 'EUA (€/t)', angle: -90, position: 'insideLeft', offset: 8, style: { fontSize: 10, fill: '#64748b' } }}
          />
          <Tooltip
            cursor={{ strokeDasharray: '3 3' }}
            contentStyle={{ background: '#0f1117', border: '1px solid #1e293b', fontSize: 11 }}
            formatter={(v, name) => [`${(v as number).toFixed(1)}`, String(name)]}
          />
          <Legend wrapperStyle={{ fontSize: 11, paddingTop: 4 }} />
          {years.map((y, i) => (
            <Scatter
              key={y}
              name={String(y)}
              data={byYear.get(y)!}
              fill={YEAR_COLORS[i % YEAR_COLORS.length]}
              opacity={0.7}
              shape="circle"
            />
          ))}
        </ScatterChart>
      </ResponsiveContainer>
    </div>
  )
}

// TTF monthly seasonality: 5yr avg vs current year
const Y_CAP = 150 // cap axis at 150 to prevent 2022 crisis spikes from distorting IQR

function TtfSeasonality({ months }: { months: TtfSeasonalMonth[] }) {
  const data = useMemo(() => {
    return months.map((m) => ({
      label: m.label,
      // Stacked bar approach for IQR box: invisible base (0 to p25) + amber box (p25 to p75)
      base: m.p25 ?? 0,
      iqr: m.p25 != null && m.p75 != null ? Math.min(m.p75, Y_CAP) - m.p25 : null,
      // Thin whisker bars: (0 to min) transparent + (min to p25) gray lower whisker
      wbase: m.min ?? 0,
      wlow: m.p25 != null && m.min != null ? m.p25 - Math.max(m.min, 0) : null,
      // Upper whisker above p75
      wtop: m.p75 ?? 0,
      whigh: m.p75 != null && m.max != null ? Math.min(m.max, Y_CAP) - m.p75 : null,
      median: m.median,
      current: m.current != null ? Math.min(m.current, Y_CAP) : null,
      _raw: m,
    }))
  }, [months])

  if (!months.some((m) => m.n_years > 0)) return null

  const f = (v: number | null | undefined) =>
    v != null ? `${v.toFixed(1)} €/MWh` : '--'

  return (
    <div className="bg-card border border-border rounded-lg p-4">
      <div className="flex items-center justify-between mb-3">
        <h2 className="text-sm font-semibold text-foreground">
          TTF monthly seasonality - IQR box (€/MWh, historical 2019-present)
        </h2>
        <span className="text-xs text-muted-foreground">axis capped at {Y_CAP}</span>
      </div>
      <ResponsiveContainer width="100%" height={260}>
        <ComposedChart data={data} margin={{ top: 8, right: 16, bottom: 0, left: 0 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
          <XAxis dataKey="label" tick={{ fontSize: 10, fill: '#64748b' }} tickLine={false} />
          <YAxis
            tick={{ fontSize: 10, fill: '#64748b' }}
            tickLine={false}
            axisLine={false}
            width={34}
            domain={[0, Y_CAP]}
          />
          <Tooltip
            contentStyle={{ background: '#0f1117', border: '1px solid #1e293b', fontSize: 11 }}
            content={({ active, payload, label }) => {
              if (!active || !payload?.length) return null
              const d = payload[0]?.payload as (typeof data)[0]
              const r = d._raw
              return (
                <div className="bg-card border border-border rounded p-2 text-xs space-y-0.5">
                  <p className="font-medium text-foreground mb-1">{label} ({r.n_years}yr)</p>
                  {r.current != null && (
                    <p className="text-sky-400">Current: {f(r.current)}</p>
                  )}
                  <p className="text-amber-400">Median: {f(r.median)}</p>
                  <p className="text-muted-foreground">IQR: {f(r.p25)} - {f(r.p75)}</p>
                  <p className="text-muted-foreground">Range: {f(r.min)} - {f(r.max)}{r.max != null && r.max > Y_CAP ? ' (capped)' : ''}</p>
                </div>
              )
            }}
          />
          {/* Lower whisker: transparent base + thin gray bar from min to p25 */}
          <Bar dataKey="wbase" stackId="wsk" fill="transparent" isAnimationActive={false} legendType="none" />
          <Bar dataKey="wlow" stackId="wsk" fill="#475569" fillOpacity={0.7} barSize={3} isAnimationActive={false} legendType="none" />
          {/* IQR box: transparent base from 0 to p25, amber box from p25 to p75 */}
          <Bar dataKey="base" stackId="iqr" fill="transparent" isAnimationActive={false} legendType="none" />
          <Bar dataKey="iqr" stackId="iqr" fill="#f59e0b" fillOpacity={0.35} radius={[2, 2, 0, 0]} isAnimationActive={false} name="IQR (p25-p75)" />
          {/* Upper whisker: transparent base at p75 + thin gray bar to max */}
          <Bar dataKey="wtop" stackId="upr" fill="transparent" isAnimationActive={false} legendType="none" />
          <Bar dataKey="whigh" stackId="upr" fill="#475569" fillOpacity={0.7} barSize={3} isAnimationActive={false} legendType="none" />
          {/* Median as dots floating at the right height */}
          <Line
            dataKey="median"
            stroke="#f59e0b"
            strokeWidth={0}
            dot={{ r: 3, fill: '#f59e0b', strokeWidth: 0 }}
            activeDot={false}
            isAnimationActive={false}
            connectNulls={false}
            name="Median"
          />
          {/* Current month spot price as highlighted blue dot */}
          <Line
            dataKey="current"
            stroke="#38bdf8"
            strokeWidth={0}
            dot={{ r: 5, fill: '#38bdf8', stroke: '#0f1117', strokeWidth: 1.5 }}
            activeDot={false}
            isAnimationActive={false}
            connectNulls={false}
            name="Current"
          />
          <Legend
            wrapperStyle={{ fontSize: 11, paddingTop: 8 }}
            formatter={(value) =>
              value === 'IQR (p25-p75)' ? 'IQR p25-p75' :
              value === 'Median' ? 'Median' :
              value === 'Current' ? 'Current spot' : value
            }
          />
        </ComposedChart>
      </ResponsiveContainer>
    </div>
  )
}

// TTF minus NBP spread - the UK/EU gas basis
function TtfNbpSpread({ rows }: { rows: PricesDailyPoint[] }) {
  const data = useMemo(() => {
    const cutStr = cutoffDate('2Y')
    return rows
      .filter((r) => (cutStr == null || r.price_date >= cutStr) && r.ttf_eur_mwh != null && r.nbp_eur_mwh != null)
      .map((r) => ({
        label: r.price_date.slice(0, 10),
        spread: parseFloat(((r.ttf_eur_mwh as number) - (r.nbp_eur_mwh as number)).toFixed(2)),
      }))
  }, [rows])

  if (data.length === 0) return null

  const avg = data.reduce((a, b) => a + b.spread, 0) / data.length
  const latestSpread = data[data.length - 1]?.spread ?? null

  return (
    <div className="bg-card border border-border rounded-lg p-4">
      <div className="flex items-center gap-4 mb-3">
        <h2 className="text-sm font-semibold text-foreground">TTF minus NBP basis (€/MWh, trailing 2Y)</h2>
        <span className="text-xs text-muted-foreground ml-auto">
          Latest: <span className="font-semibold text-foreground">{latestSpread != null ? `${latestSpread > 0 ? '+' : ''}${latestSpread.toFixed(2)}` : '--'}</span>
          {' '}&bull;{' '}2Y avg: <span className="font-semibold text-foreground">{`${avg > 0 ? '+' : ''}${avg.toFixed(2)}`}</span>
        </span>
      </div>
      <ResponsiveContainer width="100%" height={200}>
        <LineChart data={data} margin={{ top: 4, right: 16, bottom: 0, left: 0 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
          <XAxis
            dataKey="label"
            tick={{ fontSize: 10, fill: '#64748b' }}
            tickLine={false}
            interval="preserveStartEnd"
          />
          <YAxis
            tick={{ fontSize: 10, fill: '#64748b' }}
            tickLine={false}
            axisLine={false}
            width={36}
          />
          <Tooltip
            contentStyle={{ background: '#0f1117', border: '1px solid #1e293b', fontSize: 11 }}
            formatter={(v) => [`${(v as number).toFixed(2)} €/MWh`, 'TTF - NBP']}
          />
          <ReferenceLine y={0} stroke="#475569" strokeDasharray="4 2" />
          <ReferenceLine y={avg} stroke="#a78bfa" strokeDasharray="3 3" strokeOpacity={0.6} label={{ value: 'avg', position: 'right', fontSize: 9, fill: '#a78bfa' }} />
          <Line dataKey="spread" name="TTF - NBP" stroke="#60a5fa" dot={false} strokeWidth={1.5} connectNulls />
        </LineChart>
      </ResponsiveContainer>
      <p className="text-xs text-muted-foreground mt-1">Positive = TTF premium over NBP (EU gas more expensive than UK)</p>
    </div>
  )
}

// TTF minus HH (converted to EUR/MWh) - the LNG arbitrage spread
function TtfHhSpread({ rows }: { rows: PricesDailyPoint[] }) {
  const data = useMemo(() => {
    const cutStr = cutoffDate('2Y')
    return rows
      .filter((r) => (cutStr == null || r.price_date >= cutStr) && r.ttf_eur_mwh != null && r.hh_eur_mwh != null)
      .map((r) => ({
        label: r.price_date.slice(0, 10),
        spread: parseFloat(((r.ttf_eur_mwh as number) - (r.hh_eur_mwh as number)).toFixed(2)),
      }))
  }, [rows])

  if (data.length === 0) return null

  const avg = data.reduce((a, b) => a + b.spread, 0) / data.length
  const latestSpread = data[data.length - 1]?.spread ?? null

  return (
    <div className="bg-card border border-border rounded-lg p-4">
      <div className="flex items-center gap-4 mb-3">
        <h2 className="text-sm font-semibold text-foreground">TTF minus Henry Hub LNG spread (€/MWh, trailing 2Y)</h2>
        <span className="text-xs text-muted-foreground ml-auto">
          Latest: <span className="font-semibold text-foreground">{latestSpread != null ? `${latestSpread > 0 ? '+' : ''}${latestSpread.toFixed(2)}` : '--'}</span>
          {' '}&bull;{' '}2Y avg: <span className="font-semibold text-foreground">{`${avg > 0 ? '+' : ''}${avg.toFixed(2)}`}</span>
        </span>
      </div>
      <ResponsiveContainer width="100%" height={200}>
        <LineChart data={data} margin={{ top: 4, right: 16, bottom: 0, left: 0 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
          <XAxis
            dataKey="label"
            tick={{ fontSize: 10, fill: '#64748b' }}
            tickLine={false}
            interval="preserveStartEnd"
          />
          <YAxis
            tick={{ fontSize: 10, fill: '#64748b' }}
            tickLine={false}
            axisLine={false}
            width={36}
          />
          <Tooltip
            contentStyle={{ background: '#0f1117', border: '1px solid #1e293b', fontSize: 11 }}
            formatter={(v) => [`${(v as number).toFixed(2)} €/MWh`, 'TTF - HH (EUR equiv.)']}
          />
          <ReferenceLine y={0} stroke="#475569" strokeDasharray="4 2" />
          <ReferenceLine y={avg} stroke="#a78bfa" strokeDasharray="3 3" strokeOpacity={0.6} label={{ value: 'avg', position: 'right', fontSize: 9, fill: '#a78bfa' }} />
          <Line dataKey="spread" name="TTF - HH" stroke="#fb923c" dot={false} strokeWidth={1.5} connectNulls />
        </LineChart>
      </ResponsiveContainer>
      <p className="text-xs text-muted-foreground mt-1">
        HH converted to EUR/MWh (1 MMBtu = 0.293 MWh). Positive = European gas more expensive than US; drives LNG exports to Europe.
      </p>
    </div>
  )
}

const TENOR_COLORS: Record<string, string> = {
  Q1: '#818cf8',
  Q2: '#818cf8',
  Q3: '#818cf8',
  Q4: '#818cf8',
  SUM: '#f59e0b',
  WIN: '#60a5fa',
  CAL: '#6ee7b7',
}


const SNAPSHOT_COLORS: Record<string, string> = {
  'today':  '#60a5fa',
  '-30d':   '#a78bfa',
  '-180d':  '#34d399',
  '-365d':  '#f97316',
}

const SNAPSHOT_LABELS: Record<string, string> = {
  'today':  'Today',
  '-30d':   '30d ago',
  '-180d':  '6m ago',
  '-365d':  '1yr ago',
}

// Order for legend/line rendering (most-recent last so it renders on top)
const SNAPSHOT_ORDER = ['-365d', '-180d', '-30d', 'today']

function TtfCurveShift({ snapshots }: { snapshots: TtfCurveSnapshotRow[] }) {
  if (snapshots.length === 0) return null

  // Build a unified set of contracts ordered by sort_key, pivot to [{contract, today, -30d, ...}]
  const byLabel = new Map<string, Map<string, number>>()
  for (const r of snapshots) {
    if (!byLabel.has(r.snapshot_label)) byLabel.set(r.snapshot_label, new Map())
    byLabel.get(r.snapshot_label)!.set(r.contract, r.settlement)
  }

  // Contract ordering from the "today" snapshot (most complete)
  const todayRows = snapshots.filter((r) => r.snapshot_label === 'today')
    .sort((a, b) => a.sort_key - b.sort_key)
  const contracts = todayRows.map((r) => r.contract)

  const chartData = contracts.map((contract) => {
    const row: Record<string, string | number | null> = { contract }
    for (const label of SNAPSHOT_ORDER) {
      row[label] = byLabel.get(label)?.get(contract) ?? null
    }
    return row
  })

  const availableLabels = SNAPSHOT_ORDER.filter((l) => byLabel.has(l))

  return (
    <div className="bg-card border border-border rounded-lg p-4">
      <div className="flex items-center gap-4 mb-3">
        <h2 className="text-sm font-semibold text-foreground">TTF curve shift (€/MWh)</h2>
        <div className="flex items-center gap-3 ml-auto text-xs text-muted-foreground">
          {availableLabels.map((label) => (
            <span key={label} className="flex items-center gap-1">
              <span
                className="inline-block w-5 h-0.5"
                style={{ background: SNAPSHOT_COLORS[label], display: 'inline-block', height: 2, width: 18, verticalAlign: 'middle' }}
              />
              {SNAPSHOT_LABELS[label]}
            </span>
          ))}
        </div>
      </div>
      <ResponsiveContainer width="100%" height={200}>
        <LineChart data={chartData} margin={{ top: 4, right: 16, bottom: 24, left: 0 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" vertical={false} />
          <XAxis
            dataKey="contract"
            tick={{ fontSize: 10, fill: '#64748b' }}
            tickLine={false}
            angle={-35}
            textAnchor="end"
            interval={0}
          />
          <YAxis
            tick={{ fontSize: 10, fill: '#64748b' }}
            tickLine={false}
            axisLine={false}
            domain={['auto', 'auto']}
            width={36}
          />
          <Tooltip
            contentStyle={{ background: '#0f1117', border: '1px solid #1e293b', fontSize: 11 }}
            formatter={(v: unknown, name: string | number | undefined) => [
              v != null ? `${(v as number).toFixed(2)} €/MWh` : '--',
              name != null ? (SNAPSHOT_LABELS[String(name)] ?? String(name)) : '',
            ]}
          />
          {availableLabels.map((label) => (
            <Line
              key={label}
              type="monotone"
              dataKey={label}
              stroke={SNAPSHOT_COLORS[label]}
              strokeWidth={label === 'today' ? 2 : 1.5}
              strokeOpacity={label === 'today' ? 1 : 0.7}
              dot={false}
              connectNulls
            />
          ))}
        </LineChart>
      </ResponsiveContainer>
      <p className="text-xs text-muted-foreground mt-1">
        Curve shape evolution: backwardation vs. contango, near-term risk premium shifts.
      </p>
    </div>
  )
}

function TtfForwardCurve({ rows, priceDate }: { rows: TtfCurvePoint[]; priceDate: string | null }) {
  if (rows.length === 0) return null

  const spotApprox = rows[0]?.settlement ?? null

  return (
    <div className="bg-card border border-border rounded-lg p-4">
      <div className="flex items-center gap-4 mb-3">
        <h2 className="text-sm font-semibold text-foreground">TTF forward curve (€/MWh)</h2>
        {priceDate && <span className="text-xs text-muted-foreground">settlement of {priceDate}</span>}
        <div className="flex items-center gap-3 ml-auto text-xs text-muted-foreground">
          {[
            { label: 'Quarterly', color: TENOR_COLORS.Q1 },
            { label: 'Summer', color: TENOR_COLORS.SUM },
            { label: 'Winter', color: TENOR_COLORS.WIN },
            { label: 'Calendar', color: TENOR_COLORS.CAL },
          ].map(({ label, color }) => (
            <span key={label} className="flex items-center gap-1">
              <span className="inline-block w-2.5 h-2.5 rounded-sm" style={{ background: color }} />
              {label}
            </span>
          ))}
        </div>
      </div>
      <ResponsiveContainer width="100%" height={220}>
        <BarChart data={rows} margin={{ top: 4, right: 16, bottom: 24, left: 0 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" vertical={false} />
          <XAxis
            dataKey="contract"
            tick={{ fontSize: 10, fill: '#64748b' }}
            tickLine={false}
            angle={-35}
            textAnchor="end"
            interval={0}
          />
          <YAxis
            tick={{ fontSize: 10, fill: '#64748b' }}
            tickLine={false}
            axisLine={false}
            domain={['auto', 'auto']}
            width={36}
          />
          <Tooltip
            contentStyle={{ background: '#0f1117', border: '1px solid #1e293b', fontSize: 11 }}
            formatter={(v, _name, props) => [
              `${(v as number).toFixed(2)} €/MWh`,
              props.payload?.contract ?? '',
            ]}
            labelFormatter={() => ''}
          />
          {spotApprox != null && (
            <ReferenceLine
              y={spotApprox}
              stroke="#60a5fa"
              strokeDasharray="4 2"
              strokeOpacity={0.5}
              label={{ value: 'front', position: 'right', fontSize: 9, fill: '#60a5fa' }}
            />
          )}
          <Bar dataKey="settlement" name="Settlement" radius={[2, 2, 0, 0]}>
            {rows.map((r, i) => (
              <Cell key={i} fill={TENOR_COLORS[r.tenor_type] ?? '#94a3b8'} />
            ))}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
      <p className="text-xs text-muted-foreground mt-1">
        Dashed line = near-term contract. Backwardation = market expects prices to fall.
      </p>
    </div>
  )
}

function PriceRegimeCharts({ rows }: { rows: PriceRegimePoint[] }) {
  const [win, setWin] = useState<Window>('2Y')

  const filtered = useMemo(() => {
    const cut = cutoffDate(win)
    return cut ? rows.filter((r) => r.price_date >= cut) : rows
  }, [rows, win])

  const currentVol = rows.at(-1)?.ttf_vol_30d ?? null
  const currentCorr = rows.at(-1)?.ttf_eua_corr_90d ?? null
  const maxVol = useMemo(() => {
    let m = 0
    for (const r of rows) if (r.ttf_vol_30d != null && r.ttf_vol_30d > m) m = r.ttf_vol_30d
    return m > 0 ? m : null
  }, [rows])

  const fmt = (v: number | null, d = 1) => (v != null ? v.toFixed(d) : '--')

  return (
    <div className="bg-card border border-border rounded-lg p-4">
      <div className="flex items-center justify-between mb-3">
        <h2 className="text-sm font-semibold text-foreground">Price Regime</h2>
        <div className="flex items-center gap-1">
          {(['1Y', '2Y', '5Y', 'ALL'] as Window[]).map((w) => (
            <button
              key={w}
              onClick={() => setWin(w)}
              className={`px-2 py-0.5 rounded text-xs ${
                w === win
                  ? 'bg-primary text-primary-foreground'
                  : 'text-muted-foreground hover:text-foreground hover:bg-secondary'
              }`}
            >
              {w}
            </button>
          ))}
        </div>
      </div>

      {/* Stat strip */}
      <div className="flex flex-wrap gap-6 mb-4">
        <div>
          <p className="text-xs text-muted-foreground">TTF 30d vol (now)</p>
          <p className="text-sm font-semibold text-sky-400">{fmt(currentVol)} EUR/MWh ann.</p>
        </div>
        <div>
          <p className="text-xs text-muted-foreground">TTF 30d vol (peak 2022)</p>
          <p className="text-sm font-semibold text-amber-400">{fmt(maxVol)} EUR/MWh ann.</p>
        </div>
        <div>
          <p className="text-xs text-muted-foreground">TTF-EUA 90d corr (now)</p>
          <p
            className="text-sm font-semibold"
            style={{ color: currentCorr != null && currentCorr >= 0 ? '#34d399' : '#f87171' }}
          >
            {currentCorr != null ? fmt(currentCorr, 2) : '--'}
          </p>
        </div>
      </div>

      {/* Vol chart */}
      <p className="text-xs text-muted-foreground mb-1">TTF realized volatility (30d, EUR/MWh ann.)</p>
      <ResponsiveContainer width="100%" height={130}>
        <LineChart data={filtered} margin={{ top: 2, right: 4, bottom: 2, left: 0 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
          <XAxis
            dataKey="price_date"
            tick={{ fontSize: 10, fill: '#64748b' }}
            tickLine={false}
            tickFormatter={(v: string) => v.slice(0, 7)}
            minTickGap={60}
          />
          <YAxis tick={{ fontSize: 10, fill: '#64748b' }} tickLine={false} width={36} />
          <Tooltip
            contentStyle={{ background: '#0f1117', border: '1px solid #1e293b', fontSize: 11 }}
            formatter={(v) => {
              const n = typeof v === 'number' ? v : null
              return n != null ? [`${n.toFixed(1)} EUR/MWh`, 'TTF vol'] : null
            }}
            labelFormatter={(l) => String(l).slice(0, 10)}
          />
          <Line type="monotone" dataKey="ttf_vol_30d" stroke="#38bdf8" strokeWidth={1.5} dot={false} name="TTF vol" />
          <Line type="monotone" dataKey="eua_vol_30d" stroke="#34d399" strokeWidth={1} dot={false} strokeDasharray="3 2" name="EUA vol" />
        </LineChart>
      </ResponsiveContainer>

      {/* Correlation chart */}
      <p className="text-xs text-muted-foreground mt-3 mb-1">TTF-EUA 90d rolling Pearson correlation</p>
      <ResponsiveContainer width="100%" height={120}>
        <LineChart data={filtered} margin={{ top: 2, right: 4, bottom: 2, left: 0 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
          <XAxis
            dataKey="price_date"
            tick={{ fontSize: 10, fill: '#64748b' }}
            tickLine={false}
            tickFormatter={(v: string) => v.slice(0, 7)}
            minTickGap={60}
          />
          <YAxis domain={[-1, 1]} tick={{ fontSize: 10, fill: '#64748b' }} tickLine={false} width={36} />
          <Tooltip
            contentStyle={{ background: '#0f1117', border: '1px solid #1e293b', fontSize: 11 }}
            formatter={(v) => {
              const n = typeof v === 'number' ? v : null
              return n != null ? [n.toFixed(2), 'TTF-EUA corr'] : null
            }}
            labelFormatter={(l) => String(l).slice(0, 10)}
          />
          <ReferenceLine y={0} stroke="#334155" strokeWidth={1} />
          <Line
            type="monotone"
            dataKey="ttf_eua_corr_90d"
            stroke="#a78bfa"
            strokeWidth={1.5}
            dot={false}
            name="TTF-EUA corr"
          />
        </LineChart>
      </ResponsiveContainer>

      <div className="flex gap-4 mt-2 text-xs text-muted-foreground">
        <span><span className="inline-block w-3 h-0.5 bg-sky-400 mr-1 align-middle" />TTF vol (solid)</span>
        <span><span className="inline-block w-3 h-0.5 bg-emerald-400 mr-1 align-middle" />EUA vol (dashed)</span>
        <span><span className="inline-block w-3 h-0.5 bg-violet-400 mr-1 align-middle" />TTF-EUA corr (90d)</span>
      </div>
    </div>
  )
}

// Color scale for EUR/MWh: green (cheap) -> white (mid) -> red (expensive)
function priceHeatColor(v: number | null, min: number, max: number): string {
  if (v == null) return '#1e293b'
  if (max === min) return '#334155'
  const t = (v - min) / (max - min) // 0=cheap, 1=expensive
  if (t <= 0.5) {
    // cheap: green (#4ade80) -> mid (#1e293b)
    const s = t / 0.5
    const r = Math.round(74 + (30 - 74) * s)
    const g = Math.round(222 + (41 - 222) * s)
    const b = Math.round(128 + (59 - 128) * s)
    return `rgb(${r},${g},${b})`
  }
  // mid -> expensive: (#1e293b) -> red (#ef4444)
  const s = (t - 0.5) / 0.5
  const r = Math.round(30 + (239 - 30) * s)
  const g = Math.round(41 + (68 - 41) * s)
  const b = Math.round(59 + (68 - 59) * s)
  return `rgb(${r},${g},${b})`
}

function textOnHeat(v: number | null, min: number, max: number): string {
  if (v == null) return '#475569'
  const t = max === min ? 0 : (v - min) / (max - min)
  return t < 0.2 || t > 0.8 ? '#f8fafc' : '#94a3b8'
}

const MO_ABBR = ['', 'Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']

function PowerMonthlyHeatmap({ data }: { data: PowerMonthlyResponse }) {
  const [mode, setMode] = useState<'price' | 'negpct'>('price')
  const { zones, months, cells } = data

  const lookup = useMemo(() => {
    const m: Record<string, PowerMonthlyCell> = {}
    for (const c of cells) {
      m[`${c.zone}|${String(c.yr)}-${String(c.mo).padStart(2, '0')}`] = c
    }
    return m
  }, [cells])

  // Get price range for color scale
  const vals = cells
    .map((c) => (mode === 'price' ? c.avg_eur : c.neg_day_pct))
    .filter((v): v is number => v != null)
  const minV = vals.length ? Math.min(...vals) : 0
  const maxV = vals.length ? Math.max(...vals) : 1

  return (
    <div className="bg-card border border-border rounded-lg p-4">
      <div className="flex flex-wrap items-center gap-3 mb-3">
        <h2 className="text-sm font-semibold text-foreground">Zone Power Prices - Monthly (€/MWh)</h2>
        <div className="flex items-center gap-1 ml-auto">
          {(['price', 'negpct'] as const).map((m) => (
            <button
              key={m}
              onClick={() => setMode(m)}
              className={`px-2 py-0.5 rounded text-xs ${
                m === mode
                  ? 'bg-primary text-primary-foreground'
                  : 'text-muted-foreground hover:text-foreground hover:bg-secondary'
              }`}
            >
              {m === 'price' ? 'Avg price' : 'Neg days%'}
            </button>
          ))}
        </div>
      </div>
      <p className="text-xs text-muted-foreground mb-3">
        {mode === 'price'
          ? 'Average day-ahead base price. Green = cheap, red = expensive.'
          : '% of days in the month with negative day-ahead base price.'}
      </p>
      <div className="overflow-x-auto">
        <table className="text-xs border-separate border-spacing-0.5 min-w-max">
          <thead>
            <tr>
              <th className="text-left text-muted-foreground font-normal pr-3 pb-1 whitespace-nowrap">Zone</th>
              {months.map((ym) => {
                const [yr, mo] = ym.split('-').map(Number)
                return (
                  <th key={ym} className="text-center text-muted-foreground font-normal px-0 pb-1 min-w-[44px]" title={ym}>
                    <span className="block text-[9px]">{yr}</span>
                    <span>{MO_ABBR[mo]}</span>
                  </th>
                )
              })}
            </tr>
          </thead>
          <tbody>
            {zones.map((zone) => (
              <tr key={zone}>
                <td className="text-muted-foreground pr-3 py-0.5 font-mono whitespace-nowrap">{zone}</td>
                {months.map((ym) => {
                  const cell = lookup[`${zone}|${ym}`]
                  const v = cell ? (mode === 'price' ? cell.avg_eur : cell.neg_day_pct) : null
                  const bg = priceHeatColor(v, minV, maxV)
                  const fg = textOnHeat(v, minV, maxV)
                  return (
                    <td
                      key={ym}
                      title={v != null ? `${zone} ${ym}: ${mode === 'price' ? `${v} €/MWh` : `${v}% neg days`}` : 'no data'}
                      style={{ background: bg }}
                      className="rounded py-1 text-center"
                    >
                      <span style={{ color: fg, fontSize: 9 }}>
                        {v != null ? (mode === 'price' ? Math.round(v) : v > 0 ? `${v.toFixed(0)}%` : '') : ''}
                      </span>
                    </td>
                  )
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}

function FuelSwitchingEuaSection() {
  const { data, isLoading } = useQuery<FuelSwitchingEuaResponse>({
    queryKey: ['prices-fuel-switching-eua'],
    queryFn: api.pricesFuelSwitchingEua,
    staleTime: 60 * 60 * 1000,
  })

  const rows = data?.rows?.slice(-730) ?? []  // 2 years max for chart readability

  const regimeColor = (regime: string) =>
    regime === 'gas' ? '#4ade80' : regime === 'coal' ? '#f87171' : '#facc15'

  return (
    <div className="bg-card border border-border rounded-lg p-4 mb-4">
      <div className="flex items-center gap-3 mb-3">
        <h2 className="text-sm font-semibold text-foreground">
          Fuel-Switching EUA: Carbon Price Required to Make Gas the Marginal Fuel
        </h2>
        <span className="text-xs text-muted-foreground hidden sm:inline">
          Phase 70 - EUA level where CSS = CDS (gas and coal equally competitive)
        </span>
        {data && (
          <span
            className="ml-auto text-xs font-semibold px-2 py-0.5 rounded border"
            style={{
              color: regimeColor(data.current_regime),
              borderColor: regimeColor(data.current_regime) + '60',
              background: regimeColor(data.current_regime) + '15',
            }}
          >
            {data.current_regime === 'gas' ? 'Gas marginal' : data.current_regime === 'coal' ? 'Coal marginal' : 'Transition zone'}
          </span>
        )}
      </div>

      {isLoading && <p className="text-muted-foreground text-xs">Loading fuel-switching analysis...</p>}

      {data && (
        <div className="space-y-4">
          {/* Stats */}
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            <div className="bg-muted/20 rounded-lg px-3 py-2">
              <p className="text-[10px] text-muted-foreground mb-0.5">EUA actual</p>
              <p className="text-sm font-semibold text-foreground">{data.current_eua_actual.toFixed(1)} EUR/t</p>
            </div>
            <div className="bg-muted/20 rounded-lg px-3 py-2">
              <p className="text-[10px] text-muted-foreground mb-0.5">EUA switching price</p>
              <p className="text-sm font-semibold text-foreground">{data.current_eua_switching.toFixed(1)} EUR/t</p>
              <p className="text-[10px] text-muted-foreground">CSS = CDS at this level</p>
            </div>
            <div className="bg-muted/20 rounded-lg px-3 py-2">
              <p className="text-[10px] text-muted-foreground mb-0.5">Gap to fuel switch</p>
              <p
                className="text-sm font-semibold"
                style={{ color: data.eua_gap_to_switch > 0 ? '#f87171' : '#4ade80' }}
              >
                {data.eua_gap_to_switch > 0 ? '+' : ''}{data.eua_gap_to_switch.toFixed(1)} EUR/t
              </p>
              <p className="text-[10px] text-muted-foreground">
                {data.eua_gap_to_switch > 0 ? 'EUA needs to rise to switch to gas marginal' : 'Gas would be marginal now if EUA rose'}
              </p>
            </div>
            <div className="bg-muted/20 rounded-lg px-3 py-2">
              <p className="text-[10px] text-muted-foreground mb-0.5">Last 90 days</p>
              <p className="text-sm font-semibold text-foreground">
                <span className="text-green-400">{data.days_gas_regime}d gas</span>
                {' / '}
                <span className="text-red-400">{data.days_coal_regime}d coal</span>
              </p>
            </div>
          </div>

          {/* Time series chart: EUA actual vs EUA switching */}
          <div>
            <p className="text-[10px] text-muted-foreground mb-1">
              EUA actual (white) vs fuel-switching equilibrium price (dashed green) - last 2 years.
              When actual EUA is above the switching price: gas marginal. When below: coal marginal.
            </p>
            <ResponsiveContainer width="100%" height={180}>
              <ComposedChart data={rows} margin={{ top: 4, right: 8, bottom: 0, left: -10 }}>
                <CartesianGrid strokeDasharray="2 2" stroke="#334155" />
                <XAxis dataKey="date" tick={{ fontSize: 9, fill: '#64748b' }} tickLine={false}
                  interval={Math.floor(rows.length / 6)} />
                <YAxis tick={{ fontSize: 9, fill: '#64748b' }} tickLine={false}
                  tickFormatter={(v) => `${v}`}
                  label={{ value: 'EUR/t', angle: -90, position: 'insideLeft', offset: 18, fontSize: 9, fill: '#64748b' }} />
                <Tooltip
                  contentStyle={{ background: '#1e293b', border: '1px solid #334155', fontSize: 10 }}
                  formatter={(v, name) => [typeof v === 'number' ? `${v.toFixed(1)} EUR/t` : v, name]}
                  labelStyle={{ color: '#94a3b8' }}
                />
                <Line
                  type="monotone"
                  dataKey="eua_switching"
                  stroke="#4ade80"
                  strokeDasharray="4 3"
                  strokeWidth={1.5}
                  dot={false}
                  name="EUA switching price"
                />
                <Line
                  type="monotone"
                  dataKey="eua_actual"
                  stroke="#f1f5f9"
                  strokeWidth={1.5}
                  dot={false}
                  name="EUA actual"
                />
              </ComposedChart>
            </ResponsiveContainer>
          </div>

          {/* Premium/discount bar */}
          <div>
            <p className="text-[10px] text-muted-foreground mb-1">
              EUA premium to fuel-switching price (EUR/t) - positive = gas marginal, negative = coal marginal
            </p>
            <ResponsiveContainer width="100%" height={100}>
              <ComposedChart data={rows} margin={{ top: 4, right: 8, bottom: 0, left: -10 }}>
                <CartesianGrid strokeDasharray="2 2" stroke="#334155" />
                <XAxis dataKey="date" tick={{ fontSize: 9, fill: '#64748b' }} tickLine={false}
                  interval={Math.floor(rows.length / 6)} />
                <YAxis tick={{ fontSize: 9, fill: '#64748b' }} tickLine={false}
                  tickFormatter={(v) => `${v}`} />
                <Tooltip
                  contentStyle={{ background: '#1e293b', border: '1px solid #334155', fontSize: 10 }}
                  formatter={(v) => [typeof v === 'number' ? `${v.toFixed(1)} EUR/t` : v, 'EUA premium']}
                  labelStyle={{ color: '#94a3b8' }}
                />
                <ReferenceLine y={0} stroke="#64748b" />
                <Bar dataKey="eua_premium" name="EUA premium" radius={[0, 0, 0, 0]}>
                  {rows.map((r: FuelSwitchingEuaPoint, index) => (
                    <Cell key={index} fill={r.eua_premium > 0 ? '#4ade80' : '#f87171'} />
                  ))}
                </Bar>
              </ComposedChart>
            </ResponsiveContainer>
          </div>

          <p className="text-[10px] text-muted-foreground/70 leading-relaxed">
            The fuel-switching EUA price (CSS = CDS equilibrium) is derived from the
            instantaneous gas and coal fuel costs:
            EUA_switch = (TTF / 0.49 - coal_EUR/MWh / 0.36) / 0.596.
            When actual EUA is above this level, gas-fired CCGTs are cheaper to run than
            coal plants on a total-cost basis (carbon-inclusive), making gas the marginal
            fuel that sets power prices. When EUA is below the switching price, coal is
            cheaper and sets the price - as is currently the case (switching price: {data.current_eua_switching.toFixed(1)},
            actual: {data.current_eua_actual.toFixed(1)} EUR/t, gap = {data.eua_gap_to_switch.toFixed(1)} EUR/t).
            This metric directly determines whether power prices are anchored to TTF or
            coal, which is the primary regime variable for the spark and dark spread strategy.
            In {data.days_coal_regime} of the last 90 days, coal has been the cheaper fuel;
            gas has been cheaper in only {data.days_gas_regime} days.
          </p>
        </div>
      )}
    </div>
  )
}


const SEASON_COLORS: Record<string, string> = {
  winter: '#60a5fa',
  spring: '#4ade80',
  summer: '#f97316',
  autumn: '#a78bfa',
}

function UsGasStorageSection() {
  const { data, isLoading } = useQuery<UsStorageResponse>({
    queryKey: ['prices-us-gas-storage'],
    queryFn: api.pricesUsGasStorage,
    staleTime: 60 * 60 * 1000,
  })

  const surplusColor = (pct: number) =>
    pct > 5 ? '#4ade80' : pct > 0 ? '#86efac' : pct > -5 ? '#fbbf24' : '#f87171'

  const REGION_COLORS: Record<string, string> = {
    East: '#60a5fa', Midwest: '#f472b6', Mountain: '#34d399',
    Pacific: '#fbbf24', 'South Central': '#a78bfa',
  }

  const chartData = data?.history?.map((h) => ({ date: h.week_date, total: h.total_bcf })) ?? []

  return (
    <div className="bg-card border border-border rounded-lg p-4 mb-4">
      <div className="flex items-center gap-3 mb-3">
        <h2 className="text-sm font-semibold text-foreground">
          US Natural Gas Storage (EIA weekly, Bcf)
        </h2>
        <span className="text-xs text-muted-foreground hidden sm:inline">
          Phase 75 - US storage surplus/deficit is the primary HH price driver and
          determines the transatlantic LNG arb window
        </span>
        {data && (
          <span
            className="ml-auto text-xs font-semibold px-2 py-0.5 rounded border"
            style={{
              color: surplusColor(data.vs_avg5_pct),
              borderColor: surplusColor(data.vs_avg5_pct) + '60',
              background: surplusColor(data.vs_avg5_pct) + '15',
            }}
          >
            {data.vs_avg5_pct > 0 ? '+' : ''}{data.vs_avg5_pct.toFixed(1)}% vs 5yr avg
          </span>
        )}
      </div>

      {isLoading && <p className="text-muted-foreground text-xs">Loading EIA storage data...</p>}

      {data && (
        <div className="space-y-4">
          {/* Summary stats */}
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            <div className="bg-muted/20 rounded-lg px-3 py-2">
              <p className="text-[10px] text-muted-foreground mb-0.5">Total US storage</p>
              <p className="text-sm font-semibold text-foreground">{data.total_bcf.toFixed(0)} Bcf</p>
              <p className="text-[10px] text-muted-foreground">as of {data.week_date}</p>
            </div>
            <div className="bg-muted/20 rounded-lg px-3 py-2">
              <p className="text-[10px] text-muted-foreground mb-0.5">5yr average</p>
              <p className="text-sm font-semibold text-foreground">{data.avg5_bcf.toFixed(0)} Bcf</p>
              <p className="text-[10px] text-muted-foreground">
                range: {data.min5_bcf.toFixed(0)}-{data.max5_bcf.toFixed(0)} Bcf
              </p>
            </div>
            <div className="bg-muted/20 rounded-lg px-3 py-2">
              <p className="text-[10px] text-muted-foreground mb-0.5">vs 5yr average</p>
              <p
                className="text-sm font-semibold"
                style={{ color: surplusColor(data.vs_avg5_pct) }}
              >
                {data.vs_avg5_pct > 0 ? '+' : ''}{data.vs_avg5_pct.toFixed(1)}%
              </p>
              <p className="text-[10px] text-muted-foreground">
                {Math.abs(data.total_bcf - data.avg5_bcf).toFixed(0)} Bcf{' '}
                {data.total_bcf >= data.avg5_bcf ? 'surplus' : 'deficit'}
              </p>
            </div>
            <div className="bg-muted/20 rounded-lg px-3 py-2">
              <p className="text-[10px] text-muted-foreground mb-0.5">Henry Hub</p>
              {data.hh_usd_mmbtu != null ? (
                <p className="text-sm font-semibold text-amber-400">
                  ${data.hh_usd_mmbtu.toFixed(2)}/MMBtu
                </p>
              ) : (
                <p className="text-sm text-muted-foreground">--</p>
              )}
              <p className="text-[10px] text-muted-foreground">latest price</p>
            </div>
          </div>

          {/* Historical chart */}
          {chartData.length > 0 && (
            <div>
              <p className="text-[10px] text-muted-foreground mb-1">
                Total US working gas in storage (Bcf) - last 2 years, lower 48 states.
              </p>
              <ResponsiveContainer width="100%" height={140}>
                <LineChart data={chartData} margin={{ top: 4, right: 8, bottom: 0, left: -10 }}>
                  <CartesianGrid strokeDasharray="2 2" stroke="#334155" />
                  <XAxis dataKey="date" tick={{ fontSize: 9, fill: '#64748b' }}
                    tickLine={false} tickFormatter={(v) => v.slice(0, 7)} minTickGap={60} />
                  <YAxis tick={{ fontSize: 9, fill: '#64748b' }} tickLine={false}
                    tickFormatter={(v) => v.toFixed(0)} domain={['auto', 'auto']} />
                  <Tooltip
                    contentStyle={{ background: '#1e293b', border: '1px solid #334155', fontSize: 10 }}
                    formatter={(v) => (typeof v === 'number' ? [`${v.toFixed(0)} Bcf`, 'Total storage'] : [v, ''])}
                    labelStyle={{ color: '#94a3b8' }}
                  />
                  <ReferenceLine y={data.avg5_bcf} stroke="#64748b" strokeDasharray="3 3"
                    label={{ value: '5yr avg', fill: '#64748b', fontSize: 8, position: 'insideTopRight' }} />
                  <Line type="monotone" dataKey="total" stroke="#38bdf8" dot={false} strokeWidth={1.5}
                    name="Total US storage (Bcf)" />
                </LineChart>
              </ResponsiveContainer>
            </div>
          )}

          {/* Regional breakdown table */}
          <div className="overflow-x-auto">
            <table className="w-full text-[10px]">
              <thead>
                <tr className="border-b border-border">
                  <th className="text-left text-muted-foreground py-1">Region</th>
                  <th className="text-right">Storage (Bcf)</th>
                  <th className="text-right">5yr avg</th>
                  <th className="text-right">vs avg</th>
                  <th className="text-right">Fill %</th>
                </tr>
              </thead>
              <tbody>
                {data.regions.map((r: UsStorageRegionPoint) => (
                  <tr key={r.region} className="border-b border-border/30">
                    <td className="py-1 font-medium" style={{ color: REGION_COLORS[r.region] ?? '#94a3b8' }}>
                      {r.region}
                    </td>
                    <td className="text-right text-foreground">{r.value_bcf.toFixed(0)}</td>
                    <td className="text-right text-muted-foreground">{r.avg5_bcf.toFixed(0)}</td>
                    <td
                      className="text-right font-semibold"
                      style={{ color: surplusColor(r.vs_avg5_pct) }}
                    >
                      {r.vs_avg5_pct > 0 ? '+' : ''}{r.vs_avg5_pct.toFixed(1)}%
                    </td>
                    <td className="text-right text-muted-foreground">{r.implied_fill_pct.toFixed(1)}%</td>
                  </tr>
                ))}
              </tbody>
              <tfoot>
                <tr className="border-t border-border font-semibold">
                  <td className="py-1 text-foreground">Lower 48 total</td>
                  <td className="text-right text-foreground">{data.total_bcf.toFixed(0)}</td>
                  <td className="text-right text-muted-foreground">{data.avg5_bcf.toFixed(0)}</td>
                  <td className="text-right" style={{ color: surplusColor(data.vs_avg5_pct) }}>
                    {data.vs_avg5_pct > 0 ? '+' : ''}{data.vs_avg5_pct.toFixed(1)}%
                  </td>
                  <td className="text-right text-muted-foreground">{data.implied_fill_pct.toFixed(1)}%</td>
                </tr>
              </tfoot>
            </table>
          </div>

          <p className="text-[10px] text-muted-foreground/70 leading-relaxed">
            US natural gas storage (working gas, weekly survey on Form EIA-912) determines the HH
            price level, which in turn anchors the transatlantic LNG arbitrage spread (see LNG arb
            section below). Current US total storage: {data.vs_avg5_pct > 0 ? '+' : ''}
            {data.vs_avg5_pct.toFixed(1)}% vs 5yr seasonal average ({data.total_bcf.toFixed(0)} vs {data.avg5_bcf.toFixed(0)} Bcf).
            US storage surplus suppresses HH, widens the TTF-HH spread, and incentivizes US LNG
            exports to Europe. {transatlanticStorageText(data)} South Central (Texas, Louisiana and the rest of the Gulf
            Coast) holds the most gas of the five regions.
          </p>
        </div>
      )}
    </div>
  )
}


function EuaSeasonalitySection() {
  const { data, isLoading } = useQuery<EuaSeasonalityResponse>({
    queryKey: ['prices-eua-seasonality'],
    queryFn: api.pricesEuaSeasonality,
    staleTime: 60 * 60 * 1000,
  })

  const volColor = (v: number, avg: number) => {
    if (v > avg * 1.3) return '#f87171'
    if (v > avg * 1.1) return '#fbbf24'
    return '#60a5fa'
  }

  return (
    <div className="bg-card border border-border rounded-lg p-4 mb-4">
      <div className="flex items-center gap-3 mb-3">
        <h2 className="text-sm font-semibold text-foreground">
          EU ETS Calendar: Monthly EUA Price and Realized Volatility
        </h2>
        <span className="text-xs text-muted-foreground hidden sm:inline">
          Phase 74 - surrender deadline April 30 creates Q1 vol spike; July-August quietest
        </span>
        {data && (
          <span className="ml-auto text-xs text-muted-foreground">
            {data.days_to_surrender}d to next surrender (30 Apr)
          </span>
        )}
      </div>

      {isLoading && <p className="text-muted-foreground text-xs">Loading EUA seasonality...</p>}

      {data && (
        <div className="space-y-4">
          {/* Stat cards */}
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            <div className="bg-muted/20 rounded-lg px-3 py-2">
              <p className="text-[10px] text-muted-foreground mb-0.5">Current EUA</p>
              <p className="text-sm font-semibold text-blue-400">{data.current_eua.toFixed(1)} EUR/t</p>
            </div>
            <div className="bg-muted/20 rounded-lg px-3 py-2">
              <p className="text-[10px] text-muted-foreground mb-0.5">30d realized vol</p>
              <p className="text-sm font-semibold" style={{
                color: volColor(data.current_rolling_30d_vol, data.historical_avg_vol)
              }}>
                {data.current_rolling_30d_vol.toFixed(1)}%
              </p>
              <p className="text-[10px] text-muted-foreground">vs {data.historical_avg_vol.toFixed(1)}% hist avg</p>
            </div>
            <div className="bg-muted/20 rounded-lg px-3 py-2">
              <p className="text-[10px] text-muted-foreground mb-0.5">March vol (surrender)</p>
              <p className="text-sm font-semibold text-amber-400">{data.historical_march_vol.toFixed(1)}%</p>
              <p className="text-[10px] text-muted-foreground">pre-deadline spike</p>
            </div>
            <div className="bg-muted/20 rounded-lg px-3 py-2">
              <p className="text-[10px] text-muted-foreground mb-0.5">Days to 30 Apr</p>
              <p className="text-sm font-semibold text-foreground">{data.days_to_surrender}</p>
              <p className="text-[10px] text-muted-foreground">next surrender deadline</p>
            </div>
          </div>

          {/* Monthly vol bar chart */}
          <div>
            <p className="text-[10px] text-muted-foreground mb-1">
              Monthly annualized realized volatility (%, all available history). March is highlighted
              as the pre-surrender peak; July is the summer low.
            </p>
            <ResponsiveContainer width="100%" height={160}>
              <BarChart data={data.monthly} margin={{ top: 4, right: 8, bottom: 0, left: -10 }}>
                <CartesianGrid strokeDasharray="2 2" stroke="#334155" />
                <XAxis dataKey="month" tick={{ fontSize: 9, fill: '#64748b' }} tickLine={false} />
                <YAxis tick={{ fontSize: 9, fill: '#64748b' }} tickLine={false}
                  tickFormatter={(v) => `${v.toFixed(0)}%`} />
                <Tooltip
                  contentStyle={{ background: '#1e293b', border: '1px solid #334155', fontSize: 10 }}
                  formatter={(v) => (typeof v === 'number' ? [`${v.toFixed(1)}%`, 'Realized vol (ann.)'] : [v, ''])}
                  labelStyle={{ color: '#94a3b8' }}
                />
                <ReferenceLine y={data.historical_avg_vol} stroke="#64748b" strokeDasharray="3 3"
                  label={{ value: 'avg', fill: '#64748b', fontSize: 8, position: 'insideTopRight' }} />
                <Bar dataKey="ann_vol_pct" name="Ann. vol (%)" radius={[2, 2, 0, 0]}>
                  {data.monthly.map((m: EuaMonthlySeasonalPoint) => (
                    <Cell key={m.month_num}
                      fill={m.month_num === data.current_month ? '#a78bfa'
                        : volColor(m.ann_vol_pct, data.historical_avg_vol)} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>

          <p className="text-[10px] text-muted-foreground/70 leading-relaxed">
            The EU ETS calendar creates systematic volatility seasonality. Verified emissions from
            the prior year are published in March; companies that are short must buy allowances before
            the April 30 surrender deadline. This creates the observed March-April vol spike
            ({data.historical_march_vol.toFixed(1)}% vs {data.historical_avg_vol.toFixed(1)}% full-year average).
            July is typically the quietest month ({data.monthly.find((m: EuaMonthlySeasonalPoint) => m.month_num === 7)?.ann_vol_pct.toFixed(1) ?? '--'}%)
            as compliance activity pauses between surrender (April) and the new compliance year
            (February auction). December spikes again as companies adjust positions before year-end.
            For spread analytics (CSS, CDS, FSS), EUA vol directly translates to spread vol
            since EUA enters both the gas-marginal and coal-marginal cost formulas.
          </p>
        </div>
      )}
    </div>
  )
}


function LngArbSection() {
  const { data, isLoading } = useQuery<LngArbResponse>({
    queryKey: ['prices-lng-arb'],
    queryFn: api.pricesLngArb,
    staleTime: 60 * 60 * 1000,
  })

  // Show last 3 years of data to avoid the 2022 spike dominating the y-axis
  const sourceRows = data?.rows
  const displayRows = useMemo<LngArbPoint[]>(() => {
    if (!sourceRows) return []
    const cutoff = new Date()
    cutoff.setFullYear(cutoff.getFullYear() - 3)
    const cutStr = cutoff.toISOString().slice(0, 10)
    return sourceRows.filter((r) => r.date >= cutStr)
  }, [sourceRows])

  return (
    <div className="bg-card border border-border rounded-lg p-4 mb-4">
      <div className="flex items-center gap-3 mb-3">
        <h2 className="text-sm font-semibold text-foreground">
          LNG Arbitrage: TTF vs Henry Hub (EUR/MWh)
        </h2>
        <span className="text-xs text-muted-foreground hidden sm:inline">
          Phase 72 - transatlantic LNG flow indicator; spread above breakeven = US exports to EU economic
        </span>
        {data && (
          <span
            className={`ml-auto text-xs font-semibold px-2 py-0.5 rounded border ${
              data.current_lng_economic
                ? 'text-green-400 border-green-400/40 bg-green-400/10'
                : 'text-amber-400 border-amber-400/40 bg-amber-400/10'
            }`}
          >
            {data.current_lng_economic ? 'LNG to EU economic' : 'LNG not economic'}
          </span>
        )}
      </div>

      {isLoading && <p className="text-muted-foreground text-xs">Loading LNG arb data...</p>}

      {data && (
        <div className="space-y-4">
          {/* Summary stats */}
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            <div className="bg-muted/20 rounded-lg px-3 py-2">
              <p className="text-[10px] text-muted-foreground mb-0.5">TTF (EUR/MWh)</p>
              <p className="text-sm font-semibold text-blue-400">
                {data.current_ttf.toFixed(1)}
              </p>
            </div>
            <div className="bg-muted/20 rounded-lg px-3 py-2">
              <p className="text-[10px] text-muted-foreground mb-0.5">Henry Hub (EUR eq.)</p>
              <p className="text-sm font-semibold text-amber-400">
                {data.current_hh_eur.toFixed(1)}
              </p>
            </div>
            <div className="bg-muted/20 rounded-lg px-3 py-2">
              <p className="text-[10px] text-muted-foreground mb-0.5">Arb spread</p>
              <p className="text-sm font-semibold text-green-400">
                +{data.current_arb_spread.toFixed(1)} EUR/MWh
              </p>
              <p className="text-[10px] text-muted-foreground">
                vs {data.avg_arb_spread_1y.toFixed(1)} 1yr avg
              </p>
            </div>
            <div className="bg-muted/20 rounded-lg px-3 py-2">
              <p className="text-[10px] text-muted-foreground mb-0.5">Net margin above breakeven</p>
              <p
                className={`text-sm font-semibold ${data.current_arb_net > 0 ? 'text-green-400' : 'text-red-400'}`}
              >
                {data.current_arb_net > 0 ? '+' : ''}{data.current_arb_net.toFixed(1)} EUR/MWh
              </p>
              <p className="text-[10px] text-muted-foreground">
                breakeven: {data.breakeven_cost.toFixed(0)} EUR/MWh
              </p>
            </div>
          </div>

          {/* Time series chart: TTF vs HH vs arb spread */}
          <div>
            <p className="text-[10px] text-muted-foreground mb-1">
              TTF vs Henry Hub equivalent (EUR/MWh) - last 3 years. Arb spread = TTF minus HH-EUR.
            </p>
            <ResponsiveContainer width="100%" height={200}>
              <ComposedChart data={displayRows} margin={{ top: 4, right: 8, bottom: 0, left: -10 }}>
                <CartesianGrid strokeDasharray="2 2" stroke="#334155" />
                <XAxis
                  dataKey="date"
                  tick={{ fontSize: 9, fill: '#64748b' }}
                  tickLine={false}
                  tickFormatter={(v) => v.slice(0, 7)}
                  minTickGap={60}
                />
                <YAxis
                  yAxisId="price"
                  orientation="left"
                  tick={{ fontSize: 9, fill: '#64748b' }}
                  tickLine={false}
                  tickFormatter={(v) => v.toFixed(0)}
                />
                <YAxis
                  yAxisId="spread"
                  orientation="right"
                  tick={{ fontSize: 9, fill: '#64748b' }}
                  tickLine={false}
                  tickFormatter={(v) => v.toFixed(0)}
                />
                <Tooltip
                  contentStyle={{ background: '#1e293b', border: '1px solid #334155', fontSize: 10 }}
                  formatter={(v) => (typeof v === 'number' ? v.toFixed(1) : v)}
                  labelStyle={{ color: '#94a3b8' }}
                />
                <Legend iconSize={8} wrapperStyle={{ fontSize: 9 }} />
                <Line
                  yAxisId="price"
                  type="monotone"
                  dataKey="ttf"
                  stroke="#38bdf8"
                  dot={false}
                  name="TTF (EUR/MWh)"
                  strokeWidth={1.5}
                />
                <Line
                  yAxisId="price"
                  type="monotone"
                  dataKey="hh_eur"
                  stroke="#fbbf24"
                  dot={false}
                  name="Henry Hub (EUR eq.)"
                  strokeWidth={1.5}
                />
                <Area
                  yAxisId="spread"
                  type="monotone"
                  dataKey="arb_spread"
                  stroke="#4ade80"
                  fill="#4ade8020"
                  name="Arb spread (EUR/MWh, RHS)"
                  strokeWidth={1}
                  dot={false}
                />
                <ReferenceLine
                  yAxisId="spread"
                  y={data.breakeven_cost}
                  stroke="#f87171"
                  strokeDasharray="3 3"
                  label={{ value: 'breakeven', fill: '#f87171', fontSize: 8 }}
                />
              </ComposedChart>
            </ResponsiveContainer>
          </div>

          <p className="text-[10px] text-muted-foreground/70 leading-relaxed">
            When the TTF-HH spread exceeds the all-in LNG cost (~{data.breakeven_cost.toFixed(0)} EUR/MWh:
            liquefaction tolling, spot freight, EU regasification), US LNG exporters route cargos to
            European terminals rather than Asian buyers. EU has been the premium destination for US
            LNG for {data.pct_time_economic_full.toFixed(0)}% of the full history and {data.pct_time_economic_1y.toFixed(0)}%
            of the last year. Current net margin: {data.current_arb_net.toFixed(1)} EUR/MWh above breakeven,
            explaining elevated EU LNG sendout. This mechanism anchors a structural ceiling on TTF:
            when prices rise too far above US supply cost, additional LNG flows suppress the spike
            (see the P69 storage-TTF section where TTF is 29 EUR/MWh below the pure OLS
            storage-deficit prediction, partly because LNG imports are absorbing the deficit).
          </p>
        </div>
      )}
    </div>
  )
}


function StorageTtfFundamentalSection() {
  const { data, isLoading } = useQuery<StorageTtfFundamentalResponse>({
    queryKey: ['prices-storage-ttf'],
    queryFn: api.pricesStorageTtf,
    staleTime: 60 * 60 * 1000,
  })

  const rollCorr = data?.rolling_corr?.slice(-400) ?? []

  const residualColor = (v: number) =>
    v > 5 ? '#f87171' : v < -5 ? '#4ade80' : '#94a3b8'

  return (
    <div className="bg-card border border-border rounded-lg p-4 mb-4">
      <div className="flex items-center gap-3 mb-3">
        <h2 className="text-sm font-semibold text-foreground">
          Gas Market Fundamental: EU Storage Deviation vs TTF
        </h2>
        <span className="text-xs text-muted-foreground hidden sm:inline">
          Phase 69 - storage scarcity premium and the intrinsic value of underground storage
        </span>
      </div>

      {isLoading && <p className="text-muted-foreground text-xs">Loading storage-TTF analysis...</p>}

      {data && (
        <div className="space-y-4">
          {/* Stats */}
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            <div className="bg-muted/20 rounded-lg px-3 py-2">
              <p className="text-[10px] text-muted-foreground mb-0.5">Full-sample Pearson</p>
              <p className="text-sm font-semibold text-sky-400">{data.full_pearson.toFixed(3)}</p>
            </div>
            <div className="bg-muted/20 rounded-lg px-3 py-2">
              <p className="text-[10px] text-muted-foreground mb-0.5">OLS sensitivity</p>
              <p className="text-sm font-semibold text-foreground">
                {(-data.ols_beta).toFixed(2)} EUR/MWh per pp
              </p>
              <p className="text-[10px] text-muted-foreground">1pp deficit raises TTF</p>
            </div>
            <div className="bg-muted/20 rounded-lg px-3 py-2">
              <p className="text-[10px] text-muted-foreground mb-0.5">Current storage dev</p>
              <p className="text-sm font-semibold" style={{ color: data.current_storage_dev < 0 ? '#f87171' : '#4ade80' }}>
                {data.current_storage_dev >= 0 ? '+' : ''}{data.current_storage_dev.toFixed(1)}pp
              </p>
            </div>
            <div className="bg-muted/20 rounded-lg px-3 py-2">
              <p className="text-[10px] text-muted-foreground mb-0.5">OLS fair value / actual</p>
              <p className="text-sm font-semibold text-foreground">
                {data.current_predicted_ttf.toFixed(1)} / {data.current_ttf.toFixed(1)}
              </p>
              <p className="text-[10px]" style={{ color: residualColor(data.current_residual) }}>
                residual {data.current_residual >= 0 ? '+' : ''}{data.current_residual.toFixed(1)} EUR/MWh
              </p>
            </div>
          </div>

          {/* Scatter: storage dev vs TTF, colored by season */}
          <div>
            <p className="text-[10px] text-muted-foreground mb-1">
              EU storage deviation (pp vs 5yr avg DOY) vs TTF front-month (EUR/MWh), 5-year daily, colored by season
            </p>
            <ResponsiveContainer width="100%" height={230}>
              <ScatterChart margin={{ top: 4, right: 8, bottom: 16, left: -10 }}>
                <CartesianGrid strokeDasharray="2 2" stroke="#334155" />
                <XAxis
                  dataKey="storage_dev"
                  type="number"
                  name="Storage deviation"
                  tick={{ fontSize: 9, fill: '#64748b' }}
                  tickLine={false}
                  label={{ value: 'EU storage dev (pp vs 5yr avg)', position: 'insideBottom', offset: -10, fontSize: 9, fill: '#64748b' }}
                />
                <YAxis
                  dataKey="ttf"
                  type="number"
                  name="TTF"
                  tick={{ fontSize: 9, fill: '#64748b' }}
                  tickLine={false}
                  tickFormatter={(v) => `${v}`}
                />
                <Tooltip
                  contentStyle={{ background: '#1e293b', border: '1px solid #334155', fontSize: 10 }}
                  formatter={(value, name) => [typeof value === 'number' ? value.toFixed(1) : value, name]}
                  labelStyle={{ color: '#94a3b8' }}
                />
                {(['winter', 'spring', 'summer', 'autumn'] as const).map((season) => (
                  <Scatter
                    key={season}
                    name={season}
                    data={data.scatter.filter((p) => p.season === season)}
                    fill={SEASON_COLORS[season]}
                    opacity={0.55}
                    r={2}
                  />
                ))}
                {/* Current point */}
                <Scatter
                  name="Current"
                  data={[{ storage_dev: data.current_storage_dev, ttf: data.current_ttf }]}
                  fill="#fbbf24"
                  opacity={1}
                  r={5}
                />
              </ScatterChart>
            </ResponsiveContainer>
            <div className="flex gap-3 mt-1 flex-wrap">
              {(['winter', 'spring', 'summer', 'autumn'] as const).map((s) => (
                <span key={s} className="flex items-center gap-1 text-[10px] text-muted-foreground">
                  <span className="inline-block w-2 h-2 rounded-full" style={{ background: SEASON_COLORS[s] }} />
                  {s}
                </span>
              ))}
              <span className="flex items-center gap-1 text-[10px] text-muted-foreground">
                <span className="inline-block w-2 h-2 rounded-full bg-yellow-400" />
                current
              </span>
            </div>
          </div>

          {/* Rolling 90d correlation */}
          {rollCorr.length > 0 && (
            <div>
              <p className="text-[10px] text-muted-foreground mb-1">
                Rolling 90d Pearson correlation: EU storage deviation vs TTF
              </p>
              <ResponsiveContainer width="100%" height={100}>
                <LineChart data={rollCorr} margin={{ top: 4, right: 8, bottom: 0, left: -20 }}>
                  <CartesianGrid strokeDasharray="2 2" stroke="#334155" />
                  <XAxis dataKey="date" tick={{ fontSize: 9, fill: '#64748b' }} tickLine={false}
                    interval={Math.floor(rollCorr.length / 4)} />
                  <YAxis tick={{ fontSize: 9, fill: '#64748b' }} tickLine={false} domain={[-1, 0.5]}
                    tickFormatter={(v) => v.toFixed(1)} />
                  <Tooltip
                    contentStyle={{ background: '#1e293b', border: '1px solid #334155', fontSize: 10 }}
                    formatter={(v) => [typeof v === 'number' ? v.toFixed(3) : '--', '90d Pearson']}
                    labelStyle={{ color: '#94a3b8' }}
                  />
                  <ReferenceLine y={0} stroke="#475569" strokeDasharray="3 3" />
                  <Line type="monotone" dataKey="corr" stroke="#38bdf8" dot={false} strokeWidth={1.5} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          )}

          <p className="text-[10px] text-muted-foreground/70 leading-relaxed">
            The EU gas storage fill relative to the trailing 5-year average (DOY-adjusted) is the
            primary structural driver of TTF direction. OLS slope = {data.ols_beta.toFixed(2)} EUR/MWh
            per pp of storage deviation, meaning each percentage point of storage deficit historically
            raised TTF by {(-data.ols_beta).toFixed(2)} EUR/MWh (full 2019-2026 sample, Pearson = {data.full_pearson.toFixed(2)}).
            This sensitivity is the basis of the gas storage real-option intrinsic value: a facility
            owner captures the time spread between injection and withdrawal, which scales with how
            steeply storage scarcity is priced into the forward curve (backwardation / contango slope).
            Current OLS-implied fair value: {data.current_predicted_ttf.toFixed(1)} EUR/MWh
            (storage_dev = {data.current_storage_dev.toFixed(1)}pp).
            Actual TTF = {data.current_ttf.toFixed(1)} EUR/MWh, residual ={' '}
            <span style={{ color: residualColor(data.current_residual) }}>
              {data.current_residual >= 0 ? '+' : ''}{data.current_residual.toFixed(1)} EUR/MWh
            </span>.
            {data.current_residual < -10 &&
              ' TTF is substantially below the OLS line - the market is discounting storage scarcity relative to the 2022-driven historical relationship. This implies either improved supply security (LNG availability, reduced demand) or that the 2022 crisis outlier is disproportionately anchoring the regression.'
            }
            {data.current_residual > 10 &&
              ' TTF is substantially above the OLS line - additional scarcity premia beyond storage are being priced (supply disruption risk, cold/hot weather forecast, geopolitical uncertainty).'
            }
          </p>
        </div>
      )}
    </div>
  )
}


function PricesDashboard() {
  const [window, setWindow] = useState<Window>('2Y')
  const [indexed, setIndexed] = useState(false)

  const { data, isLoading, error } = useQuery({
    queryKey: ['prices'],
    queryFn: api.prices,
    staleTime: 15 * 60 * 1000,
  })

  const { data: curveData } = useQuery({
    queryKey: ['prices-curve'],
    queryFn: api.pricesCurve,
    staleTime: 15 * 60 * 1000,
  })

  const { data: curveSnapshotsData } = useQuery({
    queryKey: ['prices-curve-snapshots'],
    queryFn: api.pricesCurveSnapshots,
    staleTime: 6 * 60 * 60 * 1000,
  })

  const { data: seasonalityData } = useQuery({
    queryKey: ['prices-seasonality'],
    queryFn: api.pricesSeasonality,
    staleTime: 24 * 60 * 60 * 1000,
  })

  const { data: regimeData } = useQuery({
    queryKey: ['prices-regime'],
    queryFn: api.pricesRegime,
    staleTime: 60 * 60 * 1000,
  })

  const { data: powerMonthlyData } = useQuery({
    queryKey: ['power-monthly'],
    queryFn: api.powerMonthly,
    staleTime: 6 * 60 * 60 * 1000,
  })

  const rows = useMemo(() => data?.rows ?? [], [data])
  const curveRows = curveData?.rows ?? []

  // Compute 2yr percentile ranks for each series
  const pctRanks = useMemo(() => {
    const cutoff = new Date()
    cutoff.setFullYear(cutoff.getFullYear() - 2)
    const cutoffStr = cutoff.toISOString().slice(0, 10)
    const recent = rows.filter((r) => r.price_date >= cutoffStr)
    const out: Partial<Record<string, number>> = {}
    for (const { key } of SERIES) {
      const k = key as keyof PricesDailyPoint
      const vals = recent.map((r) => r[k] as number | null).filter((v): v is number => v != null)
      const cur = latest(rows, k)
      if (cur == null || vals.length < 10) continue
      const sorted = [...vals].sort((a, b) => a - b)
      const pos = sorted.filter((v) => v <= cur).length
      out[key] = Math.round((pos / sorted.length) * 100)
    }
    return out
  }, [rows])

  return (
    <div className="p-4 h-full overflow-y-auto">
      {/* Stat strip */}
      <div className="flex flex-wrap items-center gap-6 mb-4">
        {SERIES.map(({ key, label, color, unit }) => {
          const v = latest(rows, key as keyof PricesDailyPoint)
          const ya = yearAgo(rows, key as keyof PricesDailyPoint)
          const yoyPct = v != null && ya != null && ya !== 0 ? ((v - ya) / Math.abs(ya)) * 100 : null
          const rank = pctRanks[key]
          const rankColor = rank != null ? (rank >= 80 ? '#f87171' : rank >= 50 ? '#fbbf24' : '#4ade80') : undefined
          return (
            <div key={key} className="flex flex-col">
              <span className="text-xs text-muted-foreground">{label}</span>
              <span className="text-sm font-semibold" style={{ color }}>
                {v != null ? `${v.toFixed(2)} ${unit}` : '-'}
              </span>
              {yoyPct != null && (
                <span className={`text-xs font-medium ${yoyPct >= 0 ? 'text-red-400' : 'text-green-400'}`}>
                  {yoyPct >= 0 ? '+' : ''}{yoyPct.toFixed(1)}% YoY
                </span>
              )}
              {rank != null && (
                <span className="text-xs" style={{ color: rankColor }}>
                  {rank}th% (2yr)
                </span>
              )}
            </div>
          )
        })}
        <div className="ml-auto flex items-center gap-2">
          <button
            onClick={() => setIndexed((v) => !v)}
            className={`px-2 py-0.5 rounded text-xs border transition-colors ${
              indexed
                ? 'bg-violet-900 border-violet-600 text-violet-200'
                : 'border-border text-muted-foreground hover:text-foreground hover:bg-secondary'
            }`}
          >
            Indexed
          </button>
          <span className="text-border text-muted-foreground">|</span>
          <div className="flex items-center gap-1">
            {WINDOWS.map((w) => (
              <button
                key={w}
                onClick={() => setWindow(w)}
                className={`px-2 py-0.5 rounded text-xs ${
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
      </div>

      <StaleBanner datasetKey="prices" variant="inline" showDates />

      {isLoading && <p className="text-muted-foreground text-sm">Loading...</p>}
      {error && <p className="text-destructive text-sm">API unavailable</p>}

      {rows.length > 0 && (
        <div className="space-y-4">
          <div className="bg-card border border-border rounded-lg p-4">
            <h2 className="text-sm font-semibold text-foreground mb-3">
              Commodity Prices{indexed ? ' - Indexed to 100 at window start' : ''}
            </h2>
            <PricesChart rows={rows} window={window} indexed={indexed} />
          </div>

          {curveRows.length > 0 && <TtfForwardCurve rows={curveRows} priceDate={curveData?.price_date ?? null} />}
          <TtfCurveShift snapshots={curveSnapshotsData?.rows ?? []} />
          <CorrelationMatrix rows={rows} />
          {(regimeData?.rows?.length ?? 0) > 0 && <PriceRegimeCharts rows={regimeData!.rows} />}
          <TtfNbpSpread rows={rows} />
          <TtfHhSpread rows={rows} />
          <TtfEuaScatter rows={rows} />
          <TtfSeasonality months={seasonalityData?.months ?? []} />
          {powerMonthlyData && <PowerMonthlyHeatmap data={powerMonthlyData} />}
          <EuaSeasonalitySection />
          <TtfWinterPremiumSection />
          <UsGasStorageSection />
          <LngArbSection />
          <FuelSwitchingEuaSection />
          <StorageTtfFundamentalSection />
        </div>
      )}

      {rows.length === 0 && !isLoading && !error && (
        <div className="flex items-center justify-center h-40 text-muted-foreground text-sm">
          No price data available yet.
        </div>
      )}
    </div>
  )
}


function TtfWinterPremiumSection() {
  const { data, isLoading } = useQuery<TtfWinterPremiumResponse>({
    queryKey: ['prices-ttf-winter-premium'],
    queryFn: api.pricesTtfWinterPremium,
    staleTime: 60 * 60 * 1000,
  })

  const years = data?.years ?? []

  // Colour: green = positive premium, red = negative, amber = partial
  const barColor = (yr: TtfWinterPremiumYear) => {
    if (yr.is_partial) return '#fbbf24'
    return (yr.premium ?? 0) >= 0 ? '#4ade80' : '#f87171'
  }

  type ChartRow = { label: string; premium: number; fill: string; is_partial: boolean }
  const chartData: ChartRow[] = years.map((yr) => ({
    label: `${yr.gas_year}${yr.is_partial ? '*' : ''}`,
    premium: yr.premium ?? 0,
    fill: barColor(yr),
    is_partial: yr.is_partial,
  }))

  return (
    <div className="bg-card border border-border rounded-lg p-4 mt-4">
      <div className="flex items-center gap-3 mb-2 flex-wrap">
        <h2 className="text-sm font-semibold text-foreground">
          TTF Winter Premium (Gas-Year Seasonal Spread)
        </h2>
        {data && (
          <span className="text-xs text-muted-foreground">
            Winter (Nov-Mar) avg minus Summer (Apr-Oct) avg TTF front-month price, by gas year.
            Positive = winter dearer than summer (normal); negative = inverted structure.
          </span>
        )}
      </div>

      {isLoading && <p className="text-muted-foreground text-xs">Loading...</p>}

      {data && years.length > 0 && (
        <div className="space-y-3">
          {/* Summary stats */}
          <div className="grid grid-cols-2 sm:grid-cols-3 gap-3">
            <div className="bg-muted/20 rounded-lg px-3 py-2">
              <p className="text-[10px] text-muted-foreground mb-0.5">Pre-crisis baseline</p>
              <p className="text-sm font-semibold text-green-400">
                {data.avg_premium_pre_crisis != null
                  ? `+${data.avg_premium_pre_crisis.toFixed(1)} EUR/MWh`
                  : '--'}
              </p>
              <p className="text-[10px] text-muted-foreground">avg gas years 2019-2020</p>
            </div>
            {(() => {
              const curYr = years.find((y) => y.gas_year === data.current_gas_year)
              return (
                <div className="bg-muted/20 rounded-lg px-3 py-2">
                  <p className="text-[10px] text-muted-foreground mb-0.5">
                    Current gas year {data.current_gas_year}
                    {curYr?.is_partial ? ' (partial)' : ''}
                  </p>
                  <p
                    className={`text-sm font-semibold ${
                      (curYr?.premium ?? 0) >= 0 ? 'text-green-400' : 'text-red-400'
                    }`}
                  >
                    {curYr?.premium != null
                      ? `${curYr.premium >= 0 ? '+' : ''}${curYr.premium.toFixed(1)} EUR/MWh`
                      : '--'}
                  </p>
                  <p className="text-[10px] text-muted-foreground">
                    W: {curYr?.winter_avg?.toFixed(1) ?? '--'} / S:{' '}
                    {curYr?.summer_avg?.toFixed(1) ?? '--'}
                  </p>
                </div>
              )
            })()}
            {(() => {
              const yr2022 = years.find((y) => y.gas_year === 2022)
              const yr2023 = years.find((y) => y.gas_year === 2023)
              return (
                <div className="bg-muted/20 rounded-lg px-3 py-2">
                  <p className="text-[10px] text-muted-foreground mb-0.5">Crisis range</p>
                  <p className="text-sm font-semibold text-amber-400">
                    {yr2022?.premium != null && yr2023?.premium != null
                      ? `${yr2022.premium.toFixed(0)} to +${yr2023.premium.toFixed(0)}`
                      : '--'}{' '}
                    EUR/MWh
                  </p>
                  <p className="text-[10px] text-muted-foreground">2022 inversion / 2023 fear premium</p>
                </div>
              )
            })()}
          </div>

          {/* Bar chart */}
          <div>
            <ResponsiveContainer width="100%" height={160}>
              <BarChart data={chartData} margin={{ top: 8, right: 8, bottom: 0, left: -10 }}>
                <CartesianGrid strokeDasharray="2 2" stroke="#334155" vertical={false} />
                <XAxis
                  dataKey="label"
                  tick={{ fontSize: 10, fill: '#94a3b8' }}
                  tickLine={false}
                />
                <YAxis
                  tick={{ fontSize: 9, fill: '#64748b' }}
                  tickLine={false}
                  tickFormatter={(v) => `${v > 0 ? '+' : ''}${v}`}
                />
                <ReferenceLine y={0} stroke="#64748b" strokeWidth={1} />
                {data.avg_premium_pre_crisis != null && (
                  <ReferenceLine
                    y={data.avg_premium_pre_crisis}
                    stroke="#22d3ee"
                    strokeDasharray="4 2"
                    strokeWidth={1}
                    label={{ value: 'baseline', position: 'insideTopRight', fontSize: 9, fill: '#22d3ee' }}
                  />
                )}
                <Tooltip
                  contentStyle={{
                    background: '#1e293b',
                    border: '1px solid #334155',
                    fontSize: 10,
                  }}
                  formatter={(v) => { const n = Number(v); return [`${n >= 0 ? '+' : ''}${n.toFixed(1)} EUR/MWh`, 'W-S premium'] }}
                  labelStyle={{ color: '#94a3b8' }}
                />
                <Bar dataKey="premium" radius={[2, 2, 0, 0]} name="Winter premium">
                  {chartData.map((entry, index) => (
                    <Cell key={`cell-${index}`} fill={entry.fill} fillOpacity={entry.is_partial ? 0.6 : 0.9} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
            <p className="text-[10px] text-muted-foreground/60 text-right">
              * partial gas year (season not yet complete) -- dashed cyan line = pre-crisis baseline (+{data.avg_premium_pre_crisis?.toFixed(1)} EUR/MWh)
            </p>
          </div>

          {/* Year detail table */}
          <div className="overflow-x-auto">
            <table className="w-full text-[10px]">
              <thead>
                <tr className="border-b border-border">
                  <th className="text-left text-muted-foreground py-1">Gas year</th>
                  <th className="text-right">Winter avg</th>
                  <th className="text-right">Summer avg</th>
                  <th className="text-right font-semibold">W-S premium</th>
                  <th className="text-left pl-2 text-muted-foreground">Narrative</th>
                </tr>
              </thead>
              <tbody>
                {years.map((yr) => {
                  const prem = yr.premium ?? 0
                  const narrative: Record<number, string> = {
                    2019: 'normal seasonal structure',
                    2020: 'pandemic demand collapse',
                    2021: 'summer spot surged ahead of supply crunch',
                    2022: 'crisis peak: summer 2022 at 151 EUR/MWh (Russian supply cut)',
                    2023: 'fear premium: markets scared of repeat crisis winter',
                    2024: 'normalization - balanced market',
                    2025: 'positive premium restored by cold winter 2025-26',
                    2026: 'summer 2026 elevated; winter expected lower (partial)',
                  }
                  return (
                    <tr key={yr.gas_year} className="border-b border-border/30">
                      <td className="py-1 font-medium text-foreground">
                        {yr.gas_year}{yr.is_partial ? '*' : ''}
                      </td>
                      <td className="text-right text-muted-foreground">
                        {yr.winter_avg?.toFixed(1) ?? '--'}
                      </td>
                      <td className="text-right text-muted-foreground">
                        {yr.summer_avg?.toFixed(1) ?? '--'}
                      </td>
                      <td
                        className={`text-right font-semibold ${
                          prem >= 5 ? 'text-green-400'
                          : prem < -10 ? 'text-red-400'
                          : prem < 0 ? 'text-amber-400'
                          : 'text-foreground'
                        }`}
                      >
                        {yr.premium != null
                          ? `${yr.premium >= 0 ? '+' : ''}${yr.premium.toFixed(1)}`
                          : '--'}
                      </td>
                      <td className="text-muted-foreground/70 pl-2">
                        {narrative[yr.gas_year] ?? ''}
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>

          <p className="text-[10px] text-muted-foreground/70 leading-relaxed">
            Storage injection economics depend on the seasonal spread: when winter prices exceed
            summer prices (positive premium), operators inject gas in summer at the lower spot price
            and withdraw in winter at a premium, earning the spread minus storage costs (typically
            2-5 EUR/MWh). Gas year 2023 shows the opposite of 2022: markets over-compensated for
            the crisis by pricing an extreme +43 EUR/MWh winter premium, representing an unusually
            attractive injection opportunity. Gas year 2026 shows a negative premium
            ({years.find((y) => y.gas_year === data.current_gas_year)?.premium?.toFixed(1) ?? '--'} EUR/MWh YTD):
            current summer spot is elevated above winter forward prices, reflecting LNG structural
            oversupply expectations for 2027 onward and a temporary summer demand spike.
          </p>
        </div>
      )}
    </div>
  )
}
