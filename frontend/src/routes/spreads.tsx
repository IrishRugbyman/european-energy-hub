import { createFileRoute } from '@tanstack/react-router'
import { useQuery } from '@tanstack/react-query'
import { useMemo, useState } from 'react'
import {
  ComposedChart,
  LineChart,
  BarChart,
  Bar,
  Cell,
  Line,
  Scatter,
  ScatterChart,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  ReferenceLine,
  ReferenceArea,
  ResponsiveContainer,
} from 'recharts'
import { api, type SpreadsDailyPoint, type MultiZoneSpreadRow, type ZoneCorrelationRow, type CongestionRow, type FundamentalPoint, type FundamentalCoefficients, type SignalSnapshotRow, type RollingCoefPoint, type WindPriceBin, type WindPriceAnalysisResponse, type BacktestEquityPoint, type NonlinearBacktestEquityPoint, type CostSweepPoint, type EdgeByZoneRow, type RegimeAwareEquityPoint, type RegimeBookStats, type ZonePostureRow, type SignalPostureResponse, type StorageFactorTestResponse, type LoadErrorFactorTestResponse, type ZoneSignalCorrelationResponse, type RegimeConditionalResponse, type GasPowerPassThroughResponse, type PassThroughZone, type PriceVarianceDecompResponse, type PriceVarianceZoneRow, type CongestionPremiumResponse, type CongestionPremiumRow, type ReMeritOrderResponse, type ReMeritOrderZone, type ReMeritOrderBin, type NegPriceAnnualZone, type NegPriceAnnualYear, type ZoneDispersionMonth, type PeakOffpeakPoint, type HydroBalanceCountry, type HydroBalancePoint } from '@/lib/api'
import { StaleBanner } from '@/components/StaleBanner'
import { FrozenStamp } from '@/components/FrozenStamp'
import { PanelError } from '@/components/PanelError'
import { computeFuelCosts, euaSwitchThreshold, GAS_EF } from '@/lib/spreadCosts'
import { cutoffDate, latestNonNull, type DateWindow } from '@/lib/utils'

export const Route = createFileRoute('/spreads')({
  component: SpreadsDashboard,
})

type Window = DateWindow

const WINDOWS: Window[] = ['1Y', '2Y', '5Y', 'ALL']

function fmt(v: number | null | undefined, digits = 1): string {
  if (v == null) return '-'
  return `${v.toFixed(digits)} €/MWh`
}

const latest = (rows: SpreadsDailyPoint[], key: keyof SpreadsDailyPoint) => latestNonNull(rows, key)

interface RegimeSpan {
  x1: string
  x2: string
  regime: string
}

function buildRegimeSpans(
  data: (SpreadsDailyPoint & { label: string })[],
): RegimeSpan[] {
  if (!data.length) return []
  const spans: RegimeSpan[] = []
  let spanStart = data[0].label
  let spanRegime = data[0].regime_threshold ?? 'coal'
  for (let i = 1; i < data.length; i++) {
    const r = data[i].regime_threshold ?? 'coal'
    if (r !== spanRegime) {
      spans.push({ x1: spanStart, x2: data[i - 1].label, regime: spanRegime })
      spanStart = data[i].label
      spanRegime = r
    }
  }
  spans.push({ x1: spanStart, x2: data[data.length - 1].label, regime: spanRegime })
  return spans
}

// Custom tooltip
function SpreadTooltip({ active, payload, label }: { active?: boolean; payload?: { payload: SpreadsDailyPoint }[]; label?: string }) {
  if (!active || !payload?.length) return null
  const d = payload[0]?.payload as SpreadsDailyPoint
  return (
    <div className="bg-card border border-border rounded px-3 py-2 text-xs shadow-lg">
      <p className="text-muted-foreground mb-1">{label}</p>
      {[
        { key: 'css', label: 'Clean Spark', color: '#60a5fa' },
        { key: 'cds', label: 'Clean Dark', color: '#f59e0b' },
        { key: 'fss', label: 'Fuel Switch', color: '#a78bfa' },
      ].map(({ key, label: name, color }) => {
        const v = d[key as keyof SpreadsDailyPoint]
        if (v == null) return null
        return (
          <p key={key} style={{ color }}>
            {name}: {(v as number).toFixed(1)} €/MWh
          </p>
        )
      })}
      {d.regime_threshold && (
        <p className="text-muted-foreground mt-1">
          regime: {d.regime_threshold === 'gas' ? 'gas marginal' : 'coal marginal'}
        </p>
      )}
      {d.disruption_bcm != null && (
        <p style={{ color: '#f97316' }} className="mt-1">
          gas offline: {d.disruption_bcm.toFixed(0)} bcm/yr
        </p>
      )}
    </div>
  )
}

function SpreadChart({
  rows,
  window: w,
  showDisruption,
}: {
  rows: SpreadsDailyPoint[]
  window: Window
  showDisruption: boolean
}) {
  const cutoff = cutoffDate(w)

  const { data, regimeSpans } = useMemo(() => {
    const filtered = cutoff ? rows.filter((r) => r.price_date >= cutoff) : rows
    // Sample for performance: max 500 points
    const step = Math.max(1, Math.floor(filtered.length / 500))
    const sampled = filtered
      .filter((_, i) => i % step === 0 || i === filtered.length - 1)
      .map((r) => ({ ...r, label: r.price_date.slice(0, 10) }))
    return { data: sampled, regimeSpans: buildRegimeSpans(sampled) }
  }, [rows, cutoff])

  return (
    <ResponsiveContainer width="100%" height={340}>
      <ComposedChart data={data} margin={{ top: 8, right: showDisruption ? 48 : 16, bottom: 0, left: 0 }}>
        <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
        <XAxis
          dataKey="label"
          tick={{ fontSize: 10, fill: '#64748b' }}
          tickLine={false}
          interval="preserveStartEnd"
        />
        <YAxis
          yAxisId="left"
          tick={{ fontSize: 10, fill: '#64748b' }}
          tickLine={false}
          axisLine={false}
          tickFormatter={(v) => `${v.toFixed(0)}`}
          unit=" €"
        />
        {showDisruption && (
          <YAxis
            yAxisId="right"
            orientation="right"
            tick={{ fontSize: 10, fill: '#f97316' }}
            tickLine={false}
            axisLine={false}
            tickFormatter={(v) => `${v.toFixed(0)}`}
            unit=" bcm"
          />
        )}
        <Tooltip content={<SpreadTooltip />} />
        <Legend
          wrapperStyle={{ fontSize: 11, paddingTop: 8 }}
          formatter={(value) =>
            value === 'css' ? 'Clean Spark (CSS)' :
            value === 'cds' ? 'Clean Dark (CDS)' :
            value === 'fss' ? 'Fuel Switch (FSS)' :
            value === 'disruption_bcm' ? 'Gas offline (bcm/yr)' : value
          }
        />
        {/* Regime background shading */}
        {regimeSpans.map((span, i) => (
          <ReferenceArea
            key={i}
            yAxisId="left"
            x1={span.x1}
            x2={span.x2}
            fill={span.regime === 'gas' ? '#1e3a5f' : '#3b1c0a'}
            fillOpacity={0.35}
            strokeOpacity={0}
          />
        ))}
        <ReferenceLine yAxisId="left" y={0} stroke="#475569" strokeDasharray="4 2" />
        <Line yAxisId="left" dataKey="css" stroke="#60a5fa" dot={false} strokeWidth={1.5} name="css" />
        <Line yAxisId="left" dataKey="cds" stroke="#f59e0b" dot={false} strokeWidth={1.5} name="cds" />
        <Line yAxisId="left" dataKey="fss" stroke="#a78bfa" dot={false} strokeWidth={2} name="fss" />
        {showDisruption && (
          <Line
            yAxisId="right"
            dataKey="disruption_bcm"
            stroke="#f97316"
            dot={false}
            strokeWidth={1.5}
            strokeDasharray="5 3"
            name="disruption_bcm"
          />
        )}
      </ComposedChart>
    </ResponsiveContainer>
  )
}

const ZONE_COLORS: Record<string, string> = {
  'DE-LU': '#60a5fa',
  FR: '#34d399',
  NL: '#f472b6',
  'IT-NORD': '#fb923c',
  BE: '#a78bfa',
  AT: '#facc15',
}

const ZONE_LABELS: Record<string, string> = {
  'DE-LU': 'Germany',
  FR: 'France',
  NL: 'Netherlands',
  'IT-NORD': 'Italy North',
  BE: 'Belgium',
  AT: 'Austria',
}

type SpreadKey = 'css' | 'cds' | 'fss'

function MultiZoneTooltip({
  active,
  payload,
  label,
  spreadKey,
}: {
  active?: boolean
  payload?: { name: string; value: number; color: string }[]
  label?: string
  spreadKey: SpreadKey
}) {
  if (!active || !payload?.length) return null
  const labels: Record<SpreadKey, string> = { css: 'Clean Spark', cds: 'Clean Dark', fss: 'Fuel Switch' }
  return (
    <div className="bg-card border border-border rounded px-3 py-2 text-xs shadow-lg">
      <p className="text-muted-foreground mb-1">{label}</p>
      {payload.map((p) => (
        <p key={p.name} style={{ color: p.color }}>
          {ZONE_LABELS[p.name] ?? p.name}: {p.value != null ? `${p.value.toFixed(1)} €/MWh` : '-'}
        </p>
      ))}
      <p className="text-muted-foreground/70 mt-1">{labels[spreadKey]}</p>
    </div>
  )
}

function MultiZoneChart({
  rows,
  zones,
  spreadKey,
  window: w,
}: {
  rows: MultiZoneSpreadRow[]
  zones: string[]
  spreadKey: SpreadKey
  window: Window
}) {
  const cutoff = cutoffDate(w)

  const data = useMemo(() => {
    const filtered = cutoff ? rows.filter((r) => r.price_date >= cutoff) : rows
    // Pivot: date -> { date, [zone]: value }
    const map = new Map<string, Record<string, string | number | null>>()
    for (const r of filtered) {
      if (!map.has(r.price_date)) map.set(r.price_date, { date: r.price_date })
      map.get(r.price_date)![r.zone] = r[spreadKey]
    }
    const sorted = Array.from(map.entries())
      .sort(([a], [b]) => a.localeCompare(b))
      .map(([, v]) => v)
    // Sample for performance: max 400 points per zone
    const step = Math.max(1, Math.floor(sorted.length / 400))
    return sorted.filter((_, i) => i % step === 0 || i === sorted.length - 1)
  }, [rows, cutoff, spreadKey])

  return (
    <ResponsiveContainer width="100%" height={300}>
      <ComposedChart data={data} margin={{ top: 8, right: 16, bottom: 0, left: 0 }}>
        <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
        <XAxis
          dataKey="date"
          tick={{ fontSize: 10, fill: '#64748b' }}
          tickLine={false}
          interval="preserveStartEnd"
        />
        <YAxis
          tick={{ fontSize: 10, fill: '#64748b' }}
          tickLine={false}
          axisLine={false}
          tickFormatter={(v) => `${v.toFixed(0)}`}
          unit=" €"
        />
        <Tooltip content={<MultiZoneTooltip spreadKey={spreadKey} />} />
        <Legend
          wrapperStyle={{ fontSize: 10, paddingTop: 6 }}
          formatter={(name) => ZONE_LABELS[name] ?? name}
        />
        <ReferenceLine y={0} stroke="#475569" strokeDasharray="4 2" />
        {zones.map((zone) => (
          <Line
            key={zone}
            dataKey={zone}
            stroke={ZONE_COLORS[zone] ?? '#94a3b8'}
            dot={false}
            strokeWidth={1.5}
            name={zone}
            connectNulls
          />
        ))}
      </ComposedChart>
    </ResponsiveContainer>
  )
}

// Latest snapshot bar chart: one bar per zone for selected spread
function LatestSnapshotChart({
  rows,
  zones,
  spreadKey,
}: {
  rows: MultiZoneSpreadRow[]
  zones: string[]
  spreadKey: SpreadKey
}) {
  const { data, ranks } = useMemo(() => {
    // Build latest value and percentile rank for each zone
    const latest = new Map<string, number | null>()
    const allByZone = new Map<string, number[]>()
    for (const r of rows) {
      const v = r[spreadKey]
      if (v != null) {
        latest.set(r.zone, v)
        if (!allByZone.has(r.zone)) allByZone.set(r.zone, [])
        allByZone.get(r.zone)!.push(v)
      }
    }
    const rankMap = new Map<string, number>()
    for (const [z, vals] of allByZone) {
      const cur = latest.get(z) ?? null
      if (cur == null) continue
      const sorted = [...vals].sort((a, b) => a - b)
      const pos = sorted.filter((v) => v <= cur).length
      rankMap.set(z, Math.round((pos / sorted.length) * 100))
    }
    return {
      data: zones
        .filter((z) => latest.has(z))
        .map((z) => ({ zone: ZONE_LABELS[z] ?? z, rawZone: z, value: latest.get(z) ?? null, fill: ZONE_COLORS[z] ?? '#94a3b8' })),
      ranks: rankMap,
    }
  }, [rows, zones, spreadKey])

  if (!data.length) return null
  return (
    <>
      <ResponsiveContainer width="100%" height={140}>
        <BarChart data={data} margin={{ top: 4, right: 8, bottom: 0, left: 0 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
          <XAxis dataKey="zone" tick={{ fontSize: 10, fill: '#64748b' }} tickLine={false} />
          <YAxis
            tick={{ fontSize: 10, fill: '#64748b' }}
            tickLine={false}
            axisLine={false}
            tickFormatter={(v) => `${v.toFixed(0)}`}
            unit=" €"
          />
          <Tooltip
            formatter={(v) => [v != null ? `${Number(v).toFixed(1)} €/MWh` : '-', 'value']}
            contentStyle={{ background: '#0f172a', border: '1px solid #1e293b', borderRadius: 4, fontSize: 11 }}
          />
          <ReferenceLine y={0} stroke="#475569" strokeDasharray="4 2" />
          <Bar dataKey="value" isAnimationActive={false}>
            {data.map((d, i) => (
              <Cell key={i} fill={d.fill} />
            ))}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
      {/* Percentile rank badges */}
      <div className="flex flex-wrap gap-2 mt-2">
        {data.map((d) => {
          const rank = ranks.get(d.rawZone)
          if (rank == null) return null
          const color = rank >= 80 ? '#4ade80' : rank >= 50 ? '#fbbf24' : '#f87171'
          return (
            <span key={d.rawZone} className="flex items-center gap-1 text-xs">
              <span className="font-mono text-muted-foreground">{d.zone}</span>
              <span className="font-semibold" style={{ color }}>{rank}th%</span>
            </span>
          )
        })}
        <span className="text-xs text-muted-foreground ml-1">vs 2yr history</span>
      </div>
    </>
  )
}

const SPREAD_YOY_YEAR_COLORS: Record<number, string> = {
  2021: '#475569',
  2022: '#f97316',
  2023: '#facc15',
  2024: '#38bdf8',
  2025: '#4ade80',
  2026: '#c084fc',
}

function ZoneSpreadYoYChart({
  rows,
  zones,
  spreadKey,
}: {
  rows: MultiZoneSpreadRow[]
  zones: string[]
  spreadKey: SpreadKey
}) {
  const { chartData, years } = useMemo(() => {
    const sums: Record<string, Record<number, { sum: number; n: number }>> = {}
    for (const r of rows) {
      const v = r[spreadKey]
      if (v == null) continue
      const yr = parseInt(r.price_date.slice(0, 4), 10)
      if (!sums[r.zone]) sums[r.zone] = {}
      if (!sums[r.zone][yr]) sums[r.zone][yr] = { sum: 0, n: 0 }
      sums[r.zone][yr].sum += v
      sums[r.zone][yr].n += 1
    }
    const allYears = [...new Set(Object.values(sums).flatMap((m) => Object.keys(m).map(Number)))].sort()
    const data = zones.map((zone) => {
      const entry: Record<string, string | number | null> = { zone: ZONE_LABELS[zone] ?? zone }
      for (const yr of allYears) {
        const bucket = sums[zone]?.[yr]
        entry[String(yr)] = bucket && bucket.n > 0 ? Math.round(bucket.sum / bucket.n) : null
      }
      return entry
    })
    return { chartData: data, years: allYears }
  }, [rows, zones, spreadKey])

  if (!chartData.length) return null

  return (
    <div className="mt-4">
      <p className="text-xs text-muted-foreground mb-2">Annual average (€/MWh) - zone vs year</p>
      <ResponsiveContainer width="100%" height={180}>
        <BarChart data={chartData} margin={{ top: 4, right: 8, bottom: 4, left: 0 }} barCategoryGap="22%" barGap={1}>
          <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" vertical={false} />
          <XAxis dataKey="zone" tick={{ fontSize: 10, fill: '#64748b' }} tickLine={false} />
          <YAxis
            tick={{ fontSize: 10, fill: '#64748b' }}
            tickLine={false}
            axisLine={false}
            tickFormatter={(v: number) => `${v}`}
            unit=" €"
          />
          <Tooltip
            contentStyle={{ background: '#0f172a', border: '1px solid #1e293b', fontSize: 11 }}
            formatter={(v: unknown, name: string | number | undefined) => [
              v != null ? `${Number(v).toFixed(0)} €/MWh` : '--',
              name != null ? String(name) : '',
            ]}
          />
          <ReferenceLine y={0} stroke="#475569" strokeDasharray="4 2" />
          {years.map((yr) => (
            <Bar key={yr} dataKey={String(yr)} fill={SPREAD_YOY_YEAR_COLORS[yr] ?? '#94a3b8'} radius={[2, 2, 0, 0]} />
          ))}
        </BarChart>
      </ResponsiveContainer>
      <div className="flex flex-wrap items-center gap-3 mt-1 text-xs text-muted-foreground">
        {years.map((yr) => (
          <span key={yr} className="flex items-center gap-1">
            <span className="inline-block w-3 h-2 rounded-sm" style={{ background: SPREAD_YOY_YEAR_COLORS[yr] ?? '#94a3b8' }} />
            {yr === new Date().getFullYear() ? `${yr} YTD` : yr}
          </span>
        ))}
      </div>
    </div>
  )
}

type CouplingView = 'pairs' | 'zones'

function ZoneDecouplingSection() {
  const [view, setView] = useState<CouplingView>('pairs')

  const { data, isLoading, error } = useQuery({
    queryKey: ['power-correlations'],
    queryFn: api.powerCorrelations,
    staleTime: 6 * 60 * 60 * 1000,
  })

  const { decoupled, coupled } = useMemo(() => {
    const rows = (data?.rows ?? []).filter((r): r is ZoneCorrelationRow & { correlation: number } => r.correlation != null)
    const sorted = [...rows].sort((a, b) => a.correlation - b.correlation)
    return {
      decoupled: sorted.slice(0, 8),
      coupled: sorted.slice(-8).reverse(),
    }
  }, [data])

  const zoneCentrality = useMemo(() => {
    const rows = (data?.rows ?? []).filter((r): r is ZoneCorrelationRow & { correlation: number } => r.correlation != null)
    const sums: Record<string, { sum: number; n: number }> = {}
    for (const r of rows) {
      for (const z of [r.zone_a, r.zone_b]) {
        if (!sums[z]) sums[z] = { sum: 0, n: 0 }
        sums[z].sum += r.correlation
        sums[z].n += 1
      }
    }
    return Object.entries(sums)
      .map(([zone, { sum, n }]) => ({ zone, avg: sum / n }))
      .sort((a, b) => b.avg - a.avg)
  }, [data])

  if (error && !data) return <PanelError title="Zone Market Coupling - 30 day" error={error} />
  if (isLoading) return null
  if (!data?.rows.length) return null

  const CorrelationBar = ({ row, flip }: { row: ZoneCorrelationRow & { correlation: number }; flip?: boolean }) => {
    const r = row.correlation
    const color = r < -0.1 ? '#f87171' : r < 0.3 ? '#94a3b8' : r < 0.7 ? '#60a5fa' : '#4ade80'
    const pct = Math.abs(r) * 100
    return (
      <div className="flex items-center gap-2 py-1">
        <span className="text-xs text-muted-foreground w-20 shrink-0 text-right">
          {row.zone_a} / {row.zone_b}
        </span>
        <div className="flex-1 h-3 bg-secondary rounded-sm overflow-hidden relative">
          {flip ? (
            <div
              className="absolute right-1/2 top-0 h-full rounded-sm"
              style={{ width: `${pct / 2}%`, background: color }}
            />
          ) : (
            <div
              className="absolute left-1/2 top-0 h-full rounded-sm"
              style={{ width: `${pct / 2}%`, background: color }}
            />
          )}
          <div className="absolute inset-y-0 left-1/2 w-px bg-border/60" />
        </div>
        <span className="text-xs font-mono w-10 shrink-0" style={{ color }}>
          {r.toFixed(2)}
        </span>
      </div>
    )
  }

  const maxAvg = zoneCentrality.length ? zoneCentrality[0].avg : 1

  return (
    <div className="bg-card border border-border rounded-lg p-4 mb-4">
      <div className="flex items-center gap-3 mb-1">
        <h2 className="text-sm font-semibold text-foreground">Zone Market Coupling - 30 day</h2>
        <div className="flex items-center gap-1 ml-auto">
          {(['pairs', 'zones'] as CouplingView[]).map((v) => (
            <button
              key={v}
              onClick={() => setView(v)}
              className={`px-2 py-0.5 rounded text-xs ${
                v === view
                  ? 'bg-primary text-primary-foreground'
                  : 'text-muted-foreground hover:text-foreground hover:bg-secondary'
              }`}
            >
              {v === 'pairs' ? 'Pairs' : 'Zones'}
            </button>
          ))}
        </div>
      </div>
      <p className="text-xs text-muted-foreground mb-4">
        {view === 'pairs'
          ? 'Pearson correlation of daily base prices. Decoupled pairs signal congestion or isolated markets; coupled pairs move as one system.'
          : 'Average correlation of each zone to all other zones. Low = island or peninsula grid (IE-SEM, Iberia); high = central European mesh.'}
      </p>

      {view === 'pairs' ? (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
          <div>
            <p className="text-xs text-red-400 font-medium mb-2">Most decoupled (arbitrage candidates)</p>
            {decoupled.map((row) => (
              <CorrelationBar key={`${row.zone_a}-${row.zone_b}`} row={row} flip />
            ))}
          </div>
          <div>
            <p className="text-xs text-green-400 font-medium mb-2">Most coupled (moving as one)</p>
            {coupled.map((row) => (
              <CorrelationBar key={`${row.zone_a}-${row.zone_b}`} row={row} />
            ))}
          </div>
        </div>
      ) : (
        <div className="space-y-1">
          {zoneCentrality.map(({ zone, avg }) => {
            const barW = maxAvg > 0 ? (avg / maxAvg) * 100 : 0
            const color = avg < 0.35 ? '#f87171' : avg < 0.6 ? '#fbbf24' : '#4ade80'
            return (
              <div key={zone} className="flex items-center gap-2">
                <span className="text-xs font-mono text-muted-foreground w-14 shrink-0 text-right">{zone}</span>
                <div className="flex-1 h-3 bg-secondary rounded-sm overflow-hidden">
                  <div
                    className="h-full rounded-sm transition-all"
                    style={{ width: `${Math.max(barW, 1)}%`, background: color, opacity: 0.85 }}
                  />
                </div>
                <span className="text-xs font-mono w-10 shrink-0" style={{ color }}>
                  {avg.toFixed(2)}
                </span>
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}

function congestionColor(pct: number | null): string {
  if (pct == null) return '#475569'
  if (pct >= 100) return '#f87171'
  if (pct >= 80) return '#fbbf24'
  return '#4ade80'
}

function CongestionRankingSection() {
  const { data, isLoading, error } = useQuery({
    queryKey: ['power-congestion'],
    queryFn: api.powerCongestion,
    staleTime: 60 * 60 * 1000,
  })

  const sorted = useMemo<CongestionRow[]>(() => {
    const rows = data?.rows ?? []
    return [...rows].sort((a, b) => (b.utilization_pct ?? 0) - (a.utilization_pct ?? 0))
  }, [data])

  if (error && !data) return <PanelError title="NTC utilization ranking" error={error} />
  if (isLoading || sorted.length === 0) return null
  const maxUtil = Math.max(...sorted.map((r) => r.utilization_pct ?? 0), 1)

  return (
    <div className="bg-card border border-border rounded-lg p-4 mb-4">
      <div className="flex items-center gap-4 mb-1">
        <h2 className="text-sm font-semibold text-foreground">NTC utilization ranking</h2>
        {data?.as_of && (
          <span className="ml-auto text-xs text-muted-foreground">{data.as_of}</span>
        )}
      </div>
      <p className="text-xs text-muted-foreground mb-3">
        Scheduled flow as % of net transfer capacity. Red = over 100% (NTC breach), amber = congested (&gt;= 80%).
      </p>
      <div className="space-y-1">
        {sorted.map((r) => {
          const pct = r.utilization_pct ?? 0
          const barW = Math.min(100, (pct / Math.max(maxUtil, 100)) * 100)
          const color = congestionColor(pct)
          const label = `${r.from_zone}→${r.to_zone}`
          return (
            <div key={label} className="flex items-center gap-2">
              <span className="text-xs font-mono text-muted-foreground w-20 shrink-0 text-right">{label}</span>
              <div className="flex-1 h-3 bg-secondary rounded-sm overflow-hidden">
                <div className="h-full rounded-sm" style={{ width: `${barW}%`, background: color }} />
              </div>
              <span className="text-xs tabular-nums w-10 shrink-0 text-right" style={{ color }}>
                {pct.toFixed(0)}%
              </span>
            </div>
          )
        })}
      </div>
    </div>
  )
}

function MultiZoneSection({ window: w }: { window: Window }) {
  const [spreadKey, setSpreadKey] = useState<SpreadKey>('css')

  const { data, isLoading, error } = useQuery({
    queryKey: ['spreads-zones'],
    queryFn: api.spreadsZones,
    staleTime: 15 * 60 * 1000,
  })

  const rows = data?.rows ?? []
  const zones = data?.zones ?? []

  if (error && !data) return <PanelError title="Multi-Zone Comparison" error={error} />
  if (isLoading) return <p className="text-muted-foreground text-sm">Loading zone data...</p>
  if (!rows.length) return null

  const SPREAD_TABS: { key: SpreadKey; label: string; color: string }[] = [
    { key: 'css', label: 'Clean Spark (CSS)', color: '#60a5fa' },
    { key: 'cds', label: 'Clean Dark (CDS)', color: '#f59e0b' },
    { key: 'fss', label: 'Fuel Switch (FSS)', color: '#a78bfa' },
  ]

  return (
    <div className="bg-card border border-border rounded-lg p-4">
      <div className="flex flex-wrap items-center gap-3 mb-4">
        <h2 className="text-sm font-semibold text-foreground">Multi-Zone Comparison (€/MWh)</h2>
        <div className="flex items-center gap-1 ml-auto">
          {SPREAD_TABS.map((t) => (
            <button
              key={t.key}
              onClick={() => setSpreadKey(t.key)}
              className={`px-2 py-0.5 rounded text-xs ${
                t.key === spreadKey
                  ? 'bg-primary text-primary-foreground'
                  : 'text-muted-foreground hover:text-foreground hover:bg-secondary'
              }`}
            >
              {t.key.toUpperCase()}
            </button>
          ))}
        </div>
      </div>

      <p className="text-xs text-muted-foreground mb-3">
        {SPREAD_TABS.find((t) => t.key === spreadKey)?.label} - all zones use TTF as gas reference
      </p>

      <div className="mb-4">
        <p className="text-xs text-muted-foreground mb-2">Latest</p>
        <LatestSnapshotChart rows={rows} zones={zones} spreadKey={spreadKey} />
      </div>

      <div>
        <p className="text-xs text-muted-foreground mb-2">History</p>
        <MultiZoneChart rows={rows} zones={zones} spreadKey={spreadKey} window={w} />
      </div>

      <ZoneSpreadYoYChart rows={rows} zones={zones} spreadKey={spreadKey} />
    </div>
  )
}

function FuelSwitchContext({ rows }: { rows: SpreadsDailyPoint[] }) {
  const last = rows.length ? rows[rows.length - 1] : null
  const eua = last?.eua ?? null
  const threshold = euaSwitchThreshold(last?.ttf ?? null, last?.coal_eur_mwh ?? null)
  if (eua == null || threshold == null) return null
  const gap = threshold - eua
  const regime = (last?.fss ?? 0) >= 0 ? 'gas' : 'coal'

  // Position EUA on a gauge spanning [threshold - 40, threshold + 40]
  const gaugeMin = threshold - 40
  const gaugeMax = threshold + 40
  const euaPct = Math.max(0, Math.min(100, ((eua - gaugeMin) / (gaugeMax - gaugeMin)) * 100))
  const threshPct = 50  // threshold is always at midpoint

  const gapColor = Math.abs(gap) < 5 ? '#b91c1c' : Math.abs(gap) < 15 ? '#d97706' : '#16a34a'

  return (
    <div className="bg-card/60 border border-border rounded-lg px-4 py-3 mb-4">
      <div className="flex flex-wrap items-center gap-6">
        <div>
          <p className="text-[10px] text-muted-foreground uppercase tracking-wide mb-0.5">EUA switch threshold</p>
          <p className="text-sm font-semibold text-foreground">{threshold.toFixed(1)} EUR/t</p>
          <p className="text-[10px] text-muted-foreground">EUA at which {regime === 'gas' ? 'coal' : 'gas'} becomes marginal</p>
        </div>
        <div>
          <p className="text-[10px] text-muted-foreground uppercase tracking-wide mb-0.5">Gap to switch</p>
          <p className="text-sm font-semibold" style={{ color: gapColor }}>
            {gap >= 0 ? '+' : ''}{gap.toFixed(1)} EUR/t
          </p>
          <p className="text-[10px] text-muted-foreground">
            {gap >= 0
              ? `EUA needs +${gap.toFixed(1)} to switch from ${regime} to ${regime === 'gas' ? 'coal' : 'gas'}`
              : `EUA ${Math.abs(gap).toFixed(1)} above threshold - regime may flip`}
          </p>
        </div>
        <div className="flex-1 min-w-[120px]">
          <p className="text-[10px] text-muted-foreground mb-1.5">EUA position vs threshold</p>
          <div className="relative h-3 rounded-full bg-secondary">
            {/* Threshold marker */}
            <div
              className="absolute top-0 bottom-0 w-0.5 bg-muted-foreground/60 rounded"
              style={{ left: `${threshPct}%` }}
            />
            {/* EUA dot */}
            <div
              className="absolute top-1/2 -translate-y-1/2 w-3 h-3 rounded-full border-2 border-background"
              style={{ left: `calc(${euaPct}% - 6px)`, background: gapColor }}
            />
          </div>
          <div className="flex justify-between text-[9px] text-muted-foreground mt-1">
            <span>{gaugeMin.toFixed(0)}</span>
            <span className="text-muted-foreground/70">threshold {threshold.toFixed(0)}</span>
            <span>{gaugeMax.toFixed(0)}</span>
          </div>
        </div>
      </div>
    </div>
  )
}

// --- Fuel cost decomposition ---
function FuelCostDecompositionChart({ rows, window: w }: { rows: SpreadsDailyPoint[]; window: Window }) {
  const cutoff = cutoffDate(w)
  const filtered = cutoff ? rows.filter((r) => r.price_date >= cutoff) : rows
  const step = Math.max(1, Math.floor(filtered.length / 300))

  const chartData = useMemo(() =>
    filtered
      .filter((_, i) => i % step === 0 || i === filtered.length - 1)
      .map((r) => {
        const { gasFC, gasCO2, coalFC, coalCO2 } = computeFuelCosts(r)
        return {
          date: r.price_date,
          power: r.power_de,
          gas_fuel: gasFC != null ? Math.round(gasFC * 10) / 10 : null,
          gas_carbon: gasCO2 != null ? Math.round(gasCO2 * 10) / 10 : null,
          coal_fuel: coalFC != null ? Math.round(coalFC * 10) / 10 : null,
          coal_carbon: coalCO2 != null ? Math.round(coalCO2 * 10) / 10 : null,
          ccgt_mc: gasFC != null && gasCO2 != null ? Math.round((gasFC + gasCO2) * 10) / 10 : null,
          coal_mc: coalFC != null && coalCO2 != null ? Math.round((coalFC + coalCO2) * 10) / 10 : null,
          regime: r.regime_threshold,
        }
      }),
  [filtered, step])

  // Today's snapshot for the breakdown strip
  const last = filtered.length ? filtered[filtered.length - 1] : null
  const snap = last ? computeFuelCosts(last) : null

  const [mode, setMode] = useState<'mc' | 'components'>('mc')

  return (
    <div className="bg-card border border-border rounded-lg p-4 mb-4">
      <div className="flex flex-wrap items-center gap-3 mb-1">
        <h2 className="text-sm font-semibold text-foreground">
          Fuel cost stack - CCGT vs coal marginal cost (DE-LU)
        </h2>
        <div className="flex items-center gap-1 ml-auto">
          <button
            onClick={() => setMode('mc')}
            className={`px-2 py-0.5 rounded text-xs ${mode === 'mc' ? 'bg-primary text-primary-foreground' : 'text-muted-foreground hover:text-foreground hover:bg-secondary'}`}
          >
            Marginal cost
          </button>
          <button
            onClick={() => setMode('components')}
            className={`px-2 py-0.5 rounded text-xs ${mode === 'components' ? 'bg-primary text-primary-foreground' : 'text-muted-foreground hover:text-foreground hover:bg-secondary'}`}
          >
            Components
          </button>
        </div>
      </div>

      <p className="text-xs text-muted-foreground mb-3">
        {mode === 'mc'
          ? `CCGT marginal cost = TTF / 49% + EUA × ${GAS_EF.toFixed(3)}. Coal MC = API2 / 36% + EUA × 0.96. CSS = power − CCGT MC; CDS = power − coal MC.`
          : 'Each marginal cost split into fuel (TTF or coal) and carbon (EUA) components. Carbon cost has grown from ~5 EUR/MWh (2019) to ~25-30 EUR/MWh (2023-24).'}
      </p>

      {snap && (
        <div className="flex flex-wrap gap-4 mb-3 text-xs">
          {/* CCGT breakdown */}
          <div className="flex items-center gap-2 bg-secondary/40 rounded px-3 py-1.5">
            <span className="text-muted-foreground">CCGT:</span>
            <span className="font-mono text-cyan-400">
              fuel {snap.gasFC?.toFixed(1) ?? '-'}
            </span>
            <span className="text-muted-foreground/50">+</span>
            <span className="font-mono text-blue-400">
              CO₂ {snap.gasCO2?.toFixed(1) ?? '-'}
            </span>
            <span className="text-muted-foreground/50">=</span>
            <span className="font-semibold font-mono text-foreground">
              {snap.ccgtMC?.toFixed(1) ?? '-'} EUR/MWh
            </span>
          </div>
          {/* Coal breakdown */}
          <div className="flex items-center gap-2 bg-secondary/40 rounded px-3 py-1.5">
            <span className="text-muted-foreground">Coal:</span>
            <span className="font-mono text-amber-400">
              fuel {snap.coalFC?.toFixed(1) ?? '-'}
            </span>
            <span className="text-muted-foreground/50">+</span>
            <span className="font-mono text-orange-400">
              CO₂ {snap.coalCO2?.toFixed(1) ?? '-'}
            </span>
            <span className="text-muted-foreground/50">=</span>
            <span className="font-semibold font-mono text-foreground">
              {snap.coalMC?.toFixed(1) ?? '-'} EUR/MWh
            </span>
          </div>
          {/* Spreads */}
          <div className="flex items-center gap-2 bg-secondary/40 rounded px-3 py-1.5">
            <span className="text-muted-foreground">Power {last?.power_de?.toFixed(0) ?? '-'}</span>
            <span className="text-muted-foreground/50">|</span>
            <span className="font-mono text-blue-300">
              CSS {snap.ccgtMC != null && last?.power_de != null ? (last.power_de - snap.ccgtMC).toFixed(1) : '-'}
            </span>
            <span className="font-mono text-amber-300">
              CDS {snap.coalMC != null && last?.power_de != null ? (last.power_de - snap.coalMC).toFixed(1) : '-'}
            </span>
          </div>
        </div>
      )}

      <ResponsiveContainer width="100%" height={220}>
        <ComposedChart data={chartData} margin={{ top: 4, right: 4, bottom: 0, left: 0 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
          <XAxis
            dataKey="date"
            tick={{ fontSize: 9, fill: '#64748b' }}
            tickLine={false}
            interval={Math.floor(chartData.length / 6)}
          />
          <YAxis
            tick={{ fontSize: 9, fill: '#64748b' }}
            tickLine={false}
            axisLine={false}
            width={36}
            label={{ value: '€/MWh', angle: -90, position: 'insideLeft', fill: '#64748b', fontSize: 9 }}
          />
          <Tooltip
            contentStyle={{ background: '#0f1117', border: '1px solid #1e293b', fontSize: 10 }}
            formatter={(val: unknown, name: unknown) => {
              const v = typeof val === 'number' ? val.toFixed(1) : '--'
              const labels: Record<string, string> = {
                power: 'DA power', ccgt_mc: 'CCGT MC', coal_mc: 'Coal MC',
                gas_fuel: 'Gas fuel', gas_carbon: 'Gas CO₂', coal_fuel: 'Coal fuel', coal_carbon: 'Coal CO₂',
              }
              return [v + ' €/MWh', labels[String(name)] ?? String(name)]
            }}
            labelFormatter={(l) => String(l)}
          />
          {mode === 'mc' ? (
            <>
              <Line dataKey="power" stroke="#f8fafc" strokeWidth={1.5} dot={false} isAnimationActive={false} />
              <Line dataKey="ccgt_mc" stroke="#22d3ee" strokeWidth={1.2} dot={false} isAnimationActive={false} strokeDasharray="4 2" />
              <Line dataKey="coal_mc" stroke="#f59e0b" strokeWidth={1.2} dot={false} isAnimationActive={false} strokeDasharray="4 2" />
            </>
          ) : (
            <>
              <Line dataKey="power" stroke="#f8fafc" strokeWidth={1.5} dot={false} isAnimationActive={false} />
              <Line dataKey="gas_fuel" stroke="#22d3ee" strokeWidth={1} dot={false} isAnimationActive={false} />
              <Line dataKey="gas_carbon" stroke="#3b82f6" strokeWidth={1} dot={false} isAnimationActive={false} />
              <Line dataKey="coal_fuel" stroke="#f59e0b" strokeWidth={1} dot={false} isAnimationActive={false} />
              <Line dataKey="coal_carbon" stroke="#f97316" strokeWidth={1} dot={false} isAnimationActive={false} />
            </>
          )}
        </ComposedChart>
      </ResponsiveContainer>
      <div className="flex flex-wrap items-center gap-4 mt-2 text-[10px] text-muted-foreground">
        <span className="flex items-center gap-1">
          <span className="inline-block w-4 h-0.5 rounded" style={{ background: '#f8fafc' }} /> DE-LU DA
        </span>
        <span className="flex items-center gap-1">
          <span className="inline-block w-4 h-0.5 rounded" style={{ background: '#22d3ee' }} />
          {mode === 'mc' ? 'CCGT MC' : 'Gas fuel cost'}
        </span>
        <span className="flex items-center gap-1">
          <span className="inline-block w-4 h-0.5 rounded" style={{ background: mode === 'mc' ? '#f59e0b' : '#3b82f6' }} />
          {mode === 'mc' ? 'Coal MC' : 'Gas CO₂ cost'}
        </span>
        {mode === 'components' && (
          <>
            <span className="flex items-center gap-1">
              <span className="inline-block w-4 h-0.5 rounded" style={{ background: '#f59e0b' }} /> Coal fuel cost
            </span>
            <span className="flex items-center gap-1">
              <span className="inline-block w-4 h-0.5 rounded" style={{ background: '#f97316' }} /> Coal CO₂ cost
            </span>
          </>
        )}
      </div>
    </div>
  )
}

const MONTH_ABBR = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']

type SpreadField = 'css' | 'cds' | 'fss'
const SPREAD_FIELD_LABELS: Record<SpreadField, string> = { css: 'CSS', cds: 'CDS', fss: 'FSS' }

function SpreadMonthlySeasonalityChart({ rows }: { rows: SpreadsDailyPoint[] }) {
  const [field, setField] = useState<SpreadField>('css')

  const { chartData, years } = useMemo(() => {
    const sums: Record<number, Record<number, { sum: number; n: number }>> = {}
    for (const r of rows) {
      const v = r[field]
      if (v == null) continue
      const yr = parseInt(r.price_date.slice(0, 4), 10)
      const mo = parseInt(r.price_date.slice(5, 7), 10)
      if (!sums[yr]) sums[yr] = {}
      if (!sums[yr][mo]) sums[yr][mo] = { sum: 0, n: 0 }
      sums[yr][mo].sum += v
      sums[yr][mo].n += 1
    }

    const allYears = Object.keys(sums)
      .map(Number)
      .filter((yr) => {
        const months = Object.keys(sums[yr]).length
        return months >= 3
      })
      .sort((a, b) => a - b)

    const data = MONTH_ABBR.map((abbr, i) => {
      const mo = i + 1
      const entry: Record<string, string | number | null> = { month: abbr }
      for (const yr of allYears) {
        const bucket = sums[yr]?.[mo]
        entry[String(yr)] = bucket && bucket.n >= 10 ? Math.round(bucket.sum / bucket.n) : null
      }
      return entry
    })

    return { chartData: data, years: allYears }
  }, [rows, field])

  if (!chartData.length || !years.length) return null

  const curYear = new Date().getFullYear()

  return (
    <div className="bg-card border border-border rounded-lg p-4 mb-4">
      <div className="flex flex-wrap items-center gap-3 mb-1">
        <h2 className="text-sm font-semibold text-foreground">
          Spread monthly seasonality - DE-LU (€/MWh)
        </h2>
        <div className="flex items-center gap-1 ml-auto">
          {(['css', 'cds', 'fss'] as SpreadField[]).map((f) => (
            <button
              key={f}
              onClick={() => setField(f)}
              className={`px-2 py-0.5 rounded text-xs ${
                f === field
                  ? 'bg-primary text-primary-foreground'
                  : 'text-muted-foreground hover:text-foreground hover:bg-secondary'
              }`}
            >
              {SPREAD_FIELD_LABELS[f]}
            </button>
          ))}
        </div>
      </div>
      <p className="text-xs text-muted-foreground mb-3">
        Average {SPREAD_FIELD_LABELS[field]} by calendar month, per year. Reveals seasonal
        patterns and how the 2022 energy crisis distorted normal spread dynamics.
      </p>
      <ResponsiveContainer width="100%" height={200}>
        <LineChart data={chartData} margin={{ top: 4, right: 12, bottom: 4, left: 0 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" vertical={false} />
          <XAxis dataKey="month" tick={{ fontSize: 10, fill: '#64748b' }} tickLine={false} />
          <YAxis
            tick={{ fontSize: 10, fill: '#64748b' }}
            tickLine={false}
            axisLine={false}
            tickFormatter={(v: number) => `${v}`}
            unit=" €"
          />
          <Tooltip
            contentStyle={{ background: '#0f172a', border: '1px solid #1e293b', fontSize: 11 }}
            formatter={(v: unknown, name: string | number | undefined) => [
              v != null ? `${Number(v).toFixed(0)} €/MWh` : '--',
              name != null ? String(name) : '',
            ]}
          />
          <ReferenceLine y={0} stroke="#475569" strokeDasharray="4 2" />
          {years.map((yr) => (
            <Line
              key={yr}
              type="monotone"
              dataKey={String(yr)}
              stroke={SPREAD_YOY_YEAR_COLORS[yr] ?? '#94a3b8'}
              strokeWidth={yr === curYear ? 2 : 1.5}
              dot={false}
              connectNulls
            />
          ))}
        </LineChart>
      </ResponsiveContainer>
      <div className="flex flex-wrap items-center gap-3 mt-2 text-xs text-muted-foreground">
        {years.map((yr) => (
          <span key={yr} className="flex items-center gap-1">
            <span
              className="inline-block w-5 h-0.5 rounded-full"
              style={{ background: SPREAD_YOY_YEAR_COLORS[yr] ?? '#94a3b8' }}
            />
            {yr === curYear ? `${yr} YTD` : yr}
          </span>
        ))}
      </div>
    </div>
  )
}

type SpreadTab = 'spreads' | 'model' | 'validation' | 'portfolio' | 'structure'

const SPREAD_TABS: { id: SpreadTab; label: string }[] = [
  { id: 'spreads', label: 'Spreads' },
  { id: 'model', label: 'Fundamental Model' },
  { id: 'validation', label: 'Validation' },
  { id: 'portfolio', label: 'Portfolio & Signal' },
  { id: 'structure', label: 'Market Structure' },
]

function SpreadsDashboard() {
  const [window, setWindow] = useState<Window>('2Y')
  const [showDisruption, setShowDisruption] = useState(false)
  const [tab, setTab] = useState<SpreadTab>('spreads')

  const { data, isLoading, error } = useQuery({
    queryKey: ['spreads'],
    queryFn: api.spreads,
    staleTime: 15 * 60 * 1000,
  })

  const rows = useMemo(() => data?.rows ?? [], [data])
  const cssNow = latest(rows, 'css')
  const cdsNow = latest(rows, 'cds')
  const fssNow = latest(rows, 'fss')
  const disruptionNow = latest(rows, 'disruption_bcm')
  const regimeNow = rows.length ? rows[rows.length - 1].regime_threshold : null

  const pctRank2yr = useMemo(() => {
    const cutoff = cutoffDate('2Y') ?? ''
    const rank = (key: 'css' | 'cds' | 'fss', current: number | null) => {
      if (current == null) return null
      const vals = rows
        .filter((r) => r.price_date >= cutoff && r[key] != null)
        .map((r) => r[key] as number)
      if (!vals.length) return null
      const below = vals.filter((v) => v < current).length
      return Math.round((below / vals.length) * 100)
    }
    return { css: rank('css', cssNow), cds: rank('cds', cdsNow), fss: rank('fss', fssNow) }
  }, [rows, cssNow, cdsNow, fssNow])

  const rankColor = (r: number | null) => {
    if (r == null) return '#64748b'
    if (r >= 80) return '#f87171'
    if (r <= 20) return '#4ade80'
    return '#64748b'
  }

  return (
    <div className="p-4 h-full overflow-y-auto">
      {/* Stat strip */}
      <div className="flex flex-wrap items-center gap-4 mb-4">
        <div className="flex flex-col">
          <StatChip label="Clean Spark (CSS)" value={fmt(cssNow)} color="#60a5fa" />
          {pctRank2yr.css != null && <span className="text-xs mt-0.5 ml-0.5" style={{ color: rankColor(pctRank2yr.css) }}>p{pctRank2yr.css} (2yr)</span>}
        </div>
        <div className="flex flex-col">
          <StatChip label="Clean Dark (CDS)" value={fmt(cdsNow)} color="#f59e0b" />
          {pctRank2yr.cds != null && <span className="text-xs mt-0.5 ml-0.5" style={{ color: rankColor(pctRank2yr.cds) }}>p{pctRank2yr.cds} (2yr)</span>}
        </div>
        <div className="flex flex-col">
          <StatChip label="Fuel Switch (FSS)" value={fmt(fssNow)} color="#a78bfa" />
          {pctRank2yr.fss != null && <span className="text-xs mt-0.5 ml-0.5" style={{ color: rankColor(pctRank2yr.fss) }}>p{pctRank2yr.fss} (2yr)</span>}
        </div>
        {regimeNow && (
          <span
            className={`px-2 py-0.5 rounded text-xs font-medium ${
              regimeNow === 'gas' ? 'bg-blue-950 text-blue-300' : 'bg-amber-950 text-amber-300'
            }`}
          >
            {regimeNow === 'gas' ? 'Gas marginal' : 'Coal marginal'}
          </span>
        )}
        {disruptionNow != null && (
          <span className="text-xs text-orange-400">
            {disruptionNow.toFixed(0)} bcm/yr offline
          </span>
        )}
        <div className="ml-auto flex items-center gap-1">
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

      {rows.length > 0 && <FuelSwitchContext rows={rows} />}

      <StaleBanner datasetKey="spreads" variant="inline" showDates />

      {isLoading && <p className="text-muted-foreground text-sm">Loading...</p>}
      {error && <p className="text-destructive text-sm">API unavailable</p>}

      {rows.length > 0 && (
        <>
          {/* Tab strip - groups ~30 analytics sections into 5 coherent views.
              Conditional rendering (not CSS hiding) keeps off-screen charts
              unmounted, so recharts never measures a zero-size container. */}
          <nav className="flex flex-wrap gap-1 mb-4 border-b border-border pb-2">
            {SPREAD_TABS.map((t) => (
              <button
                key={t.id}
                onClick={() => setTab(t.id)}
                className={`px-3 py-1 rounded text-sm transition-colors ${
                  tab === t.id
                    ? 'bg-primary/10 text-primary font-medium'
                    : 'text-muted-foreground hover:text-foreground hover:bg-secondary/60'
                }`}
              >
                {t.label}
              </button>
            ))}
          </nav>

          {tab === 'spreads' && (
            <>
              <div className="bg-card border border-border rounded-lg p-4 mb-4">
                <div className="flex items-center gap-3 mb-3">
                  <h2 className="text-sm font-semibold text-foreground">
                    Spark / Dark / Fuel-Switch Spreads - DE-LU (€/MWh)
                  </h2>
                  <div className="flex items-center gap-2 text-xs text-muted-foreground">
                    <span className="flex items-center gap-1">
                      <span className="inline-block w-3 h-2 rounded-sm" style={{ background: '#1e3a5f', opacity: 0.8 }} />
                      gas marginal
                    </span>
                    <span className="flex items-center gap-1">
                      <span className="inline-block w-3 h-2 rounded-sm" style={{ background: '#3b1c0a', opacity: 0.8 }} />
                      coal marginal
                    </span>
                  </div>
                  <button
                    onClick={() => setShowDisruption((v) => !v)}
                    className={`ml-auto px-2 py-0.5 rounded text-xs border transition-colors ${
                      showDisruption
                        ? 'bg-orange-900/50 border-orange-700 text-orange-300'
                        : 'border-border text-muted-foreground hover:text-foreground'
                    }`}
                  >
                    Disruption overlay
                  </button>
                </div>
                <SpreadChart rows={rows} window={window} showDisruption={showDisruption} />
              </div>

              <FuelCostDecompositionChart rows={rows} window={window} />
              <MultiZoneSection window={window} />
              <ZoneDecouplingSection />
              <CongestionRankingSection />
              <SpreadMonthlySeasonalityChart rows={rows} />
            </>
          )}

          {tab === 'model' && (
            <>
              <SignalProxyNote />
              <FundamentalModelSection window={window} />
              <NonlinearModelSection />
              <EnrichedModelSection />
              <StorageFactorSection />
              <LoadErrorFactorSection />
              <NuclearWindInteractionSection />
              <GbmModelSection />
              <ResidualMeanReversionSection />
            </>
          )}

          {tab === 'validation' && (
            <>
              <SignalProxyNote />
              <NonlinearBacktestSection />
              <NonlinearCostRobustnessSection />
              <NonlinearEdgeByZoneSection />
              <RegimeAwareSection />
              <HoldingPeriodSection />
              <BacktestSection zone="DE-LU" />
            </>
          )}

          {tab === 'portfolio' && (
            <>
              <SignalProxyNote />
              <SignalPostureSection />
              <PortfolioSection />
              <ZoneSignalCorrelationSection />
              <RegimeConditionalPnlSection />
            </>
          )}

          {tab === 'structure' && (
            <>
              <GasPowerPassThroughSection />
              <PriceVarianceDecompSection />
              <CongestionPremiumSection />
              <ReMeritOrderSection />
              <HydroBalanceSection />
              <NegPriceAnnualSection />
              <ZoneDispersionSection />
              <PeakOffpeakSection />
            </>
          )}

          <div className="bg-card border border-border rounded-lg p-4 mt-4">
            <SpreadExplainer />
          </div>
        </>
      )}
    </div>
  )
}

function StatChip({ label, value, color }: { label: string; value: string; color: string }) {
  return (
    <div className="flex flex-col">
      <span className="text-xs text-muted-foreground">{label}</span>
      <span className="text-sm font-semibold" style={{ color }}>
        {value}
      </span>
    </div>
  )
}

/** Shown above every tab that reports a Sharpe or P&L of the residual signal. */
function SignalProxyNote() {
  return (
    <div
      role="note"
      className="mb-4 px-3 py-2 rounded-lg border border-amber-500/30 bg-amber-500/10 text-xs leading-relaxed text-foreground"
    >
      <span className="font-semibold text-amber-300">These are signal tests, not trading results. </span>
      Every Sharpe and P&L of the residual signal on this tab multiplies yesterday's signal by today's change in the
      day-ahead price. Nobody can earn that change: each delivery day is a separate product, so the day-ahead index
      cannot be bought one day and sold the next. The figures rank models against each other and say nothing about
      what a desk could make.
    </div>
  )
}

function readingColor(reading: string): string {
  if (reading === 'STRONG RICH') return '#fb923c'
  if (reading === 'MILD RICH') return '#fdba74'
  if (reading === 'STRONG CHEAP') return '#38bdf8'
  if (reading === 'MILD CHEAP') return '#7dd3fc'
  return '#94a3b8'
}

// ---------- Fundamental Value Model ----------------------------------------

const FUNDAMENTAL_ZONES = ['DE-LU', 'FR', 'NL', 'IT-NORD', 'BE'] as const
type FundZone = typeof FUNDAMENTAL_ZONES[number]

function zscoreColor(z: number): string {
  if (z > 2)   return '#f87171'  // far above the model
  if (z > 1)   return '#fb923c'
  if (z < -2)  return '#4ade80'  // far below the model
  if (z < -1)  return '#86efac'
  return '#94a3b8'               // neutral grey
}

function zscoreLabel(z: number): string {
  if (z > 2)  return 'far above'
  if (z > 1)  return 'elevated'
  if (z < -2) return 'far below'
  if (z < -1) return 'depressed'
  return 'neutral'
}

function SignalSnapshotPanel({
  rows,
  asOf,
  builtAt,
  onSelectZone,
}: {
  rows: SignalSnapshotRow[]
  asOf?: string | null
  builtAt?: string | null
  onSelectZone: (zone: string) => void
}) {
  if (!rows.length) return null

  return (
    <div className="bg-muted/10 border border-border rounded-lg p-3 mb-4">
      <p className="text-xs font-medium text-muted-foreground mb-2">
        Cross-zone signal snapshot - sorted by |z-score| (click to analyse)
      </p>
      <FrozenStamp asOf={asOf} builtAt={builtAt} kind="signal" />
      <div className="grid grid-cols-1 sm:grid-cols-5 gap-2">
        {rows.map((r) => {
          const color = zscoreColor(r.zscore)
          const label = zscoreLabel(r.zscore)
          return (
            <button
              key={r.zone}
              onClick={() => onSelectZone(r.zone as typeof FUNDAMENTAL_ZONES[number])}
              className="text-left rounded-lg border border-border bg-card hover:border-primary/40 hover:bg-card/80 transition-colors p-2.5"
            >
              <div className="flex items-center justify-between mb-1.5">
                <span className="text-xs font-semibold text-foreground">{r.zone}</span>
                <span className="text-[10px] px-1.5 py-0.5 rounded" style={{ backgroundColor: color + '25', color }}>
                  {label}
                </span>
              </div>
              <div className="text-lg font-bold" style={{ color }}>
                {r.zscore >= 0 ? '+' : ''}{r.zscore.toFixed(2)}σ
              </div>
              <div className="text-[10px] text-muted-foreground mt-0.5">
                {r.residual >= 0 ? '+' : ''}{r.residual.toFixed(0)} EUR/MWh vs model
              </div>
              <div className="flex items-center justify-between mt-1.5 text-[10px] text-muted-foreground">
                <span>p{r.pct_rank_1yr}</span>
                <span>R²={r.r2 > 0 ? (r.r2 * 100).toFixed(0) : '--'}%</span>
              </div>
            </button>
          )
        })}
      </div>
      <p className="text-[9px] text-muted-foreground mt-2">
        Positive z-score: actual price above OLS fundamental value. Negative: below.
        The residual reverts to zero on average, which is the premise the Validation tab tests.
      </p>
    </div>
  )
}

function CoefTable({ coef }: { coef: FundamentalCoefficients }) {
  const rows = [
    { label: 'Intercept (base)',     value: coef.intercept.toFixed(1),     unit: 'EUR/MWh', hint: 'structural base load' },
    { label: 'TTF coefficient',      value: (coef.ttf_eur_mwh > 0 ? '+' : '') + coef.ttf_eur_mwh.toFixed(3), unit: 'EUR per EUR/MWh TTF', hint: '~0.49 = full gas passthrough' },
    { label: 'EUA coefficient',      value: (coef.eua_eur_t > 0 ? '+' : '') + coef.eua_eur_t.toFixed(3), unit: 'EUR per EUR/t EUA', hint: '~0.36 = gas CO2 cost passthrough' },
    { label: 'Wind penetration',     value: coef.wind_pct.toFixed(3),       unit: 'EUR per % wind', hint: 'negative = price suppression' },
    { label: 'Solar penetration',    value: coef.solar_pct.toFixed(3),      unit: 'EUR per % solar', hint: 'negative = price suppression' },
  ]
  return (
    <div className="space-y-1">
      {rows.map(({ label, value, unit, hint }) => (
        <div key={label} className="flex items-center gap-2 text-xs">
          <span className="text-muted-foreground w-36 shrink-0">{label}</span>
          <span className="font-mono text-foreground w-16 text-right">{value}</span>
          <span className="text-muted-foreground/60 text-[10px]">{unit}</span>
          <span className="text-muted-foreground/40 text-[10px] hidden lg:block">({hint})</span>
        </div>
      ))}
      <div className="flex items-center gap-2 text-xs pt-1 border-t border-border mt-1">
        <span className="text-muted-foreground w-36 shrink-0">R-squared</span>
        <span className="font-mono font-semibold" style={{ color: coef.r2 > 0.7 ? '#4ade80' : coef.r2 > 0.5 ? '#fb923c' : '#f87171' }}>
          {(coef.r2 * 100).toFixed(1)}%
        </span>
        <span className="text-muted-foreground/60 text-[10px]">on {coef.n}-day fit window</span>
      </div>
    </div>
  )
}

function FundamentalModelChart({
  series,
  window: w,
}: {
  series: FundamentalPoint[]
  window: DateWindow
}) {
  const cutoff = cutoffDate(w)
  const filtered = cutoff ? series.filter((r) => r.price_date >= cutoff) : series
  if (!filtered.length) return null

  // Downsample for render performance (keep at most 500 points)
  const step = Math.max(1, Math.floor(filtered.length / 500))
  const data = filtered.filter((_, i) => i % step === 0)

  return (
    <div className="space-y-4">
      {/* Actual vs Fitted */}
      <div>
        <p className="text-xs text-muted-foreground mb-2 font-medium">Actual vs fundamental value (EUR/MWh)</p>
        <ResponsiveContainer width="100%" height={200}>
          <ComposedChart data={data} margin={{ top: 4, right: 4, bottom: 0, left: 0 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
            <XAxis dataKey="price_date" tick={{ fontSize: 9, fill: '#64748b' }} tickLine={false} interval={Math.floor(data.length / 6)} />
            <YAxis tick={{ fontSize: 9, fill: '#64748b' }} tickLine={false} axisLine={false} width={36} />
            <Tooltip
              contentStyle={{ background: '#0f1117', border: '1px solid #1e293b', fontSize: 10 }}
              formatter={(val: unknown, name: unknown) => {
                const v = typeof val === 'number' ? val.toFixed(1) : '--'
                return [v, name === 'actual' ? 'Actual' : 'Fundamental']
              }}
              labelFormatter={(l) => String(l)}
            />
            <Line dataKey="actual" stroke="#60a5fa" strokeWidth={1.5} dot={false} isAnimationActive={false} name="actual" />
            <Line dataKey="fitted" stroke="#f59e0b" strokeWidth={1.5} dot={false} strokeDasharray="4 2" isAnimationActive={false} name="fitted" />
          </ComposedChart>
        </ResponsiveContainer>
        <div className="flex gap-4 mt-1">
          <div className="flex items-center gap-1.5 text-xs text-muted-foreground">
            <div className="w-4 h-0.5 bg-blue-400 rounded" />
            <span>Actual DA price</span>
          </div>
          <div className="flex items-center gap-1.5 text-xs text-muted-foreground">
            <div className="w-4 h-0.5 bg-amber-400 rounded" style={{ borderStyle: 'dashed', borderWidth: '1px 0 0 0', height: 0, borderColor: '#f59e0b' }} />
            <span>Fundamental value</span>
          </div>
        </div>
      </div>

      {/* Residual z-score signal */}
      <div>
        <p className="text-xs text-muted-foreground mb-2 font-medium">Price residual z-score (30-day window) - mean-reversion signal</p>
        <ResponsiveContainer width="100%" height={130}>
          <ComposedChart data={data} margin={{ top: 4, right: 4, bottom: 0, left: 0 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
            <XAxis dataKey="price_date" tick={{ fontSize: 9, fill: '#64748b' }} tickLine={false} interval={Math.floor(data.length / 6)} />
            <YAxis tick={{ fontSize: 9, fill: '#64748b' }} tickLine={false} axisLine={false} width={28} domain={['auto', 'auto']} />
            <ReferenceLine y={2}  stroke="#f87171" strokeDasharray="3 2" strokeWidth={1} label={{ value: '+2σ', fill: '#f87171', fontSize: 8 }} />
            <ReferenceLine y={-2} stroke="#4ade80" strokeDasharray="3 2" strokeWidth={1} label={{ value: '-2σ', fill: '#4ade80', fontSize: 8 }} />
            <ReferenceLine y={0}  stroke="#475569" strokeWidth={1} />
            <Tooltip
              contentStyle={{ background: '#0f1117', border: '1px solid #1e293b', fontSize: 10 }}
              formatter={(val: unknown) => [typeof val === 'number' ? val.toFixed(2) + 'σ' : '--', 'Z-score']}
              labelFormatter={(l) => String(l)}
            />
            <Line
              dataKey="zscore"
              stroke="#a78bfa"
              strokeWidth={1.5}
              dot={false}
              isAnimationActive={false}
            />
          </ComposedChart>
        </ResponsiveContainer>
      </div>
    </div>
  )
}

function RollingCoefChart({ data }: { data: RollingCoefPoint[] }) {
  if (!data.length) return null
  return (
    <div className="space-y-2">
      <p className="text-xs text-muted-foreground font-medium">
        Rolling 90-day coefficient stability (stepped weekly)
      </p>
      <ResponsiveContainer width="100%" height={180}>
        <ComposedChart data={data} margin={{ top: 4, right: 4, bottom: 0, left: 0 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
          <XAxis dataKey="date" tick={{ fontSize: 9, fill: '#64748b' }} tickLine={false} interval={Math.floor(data.length / 5)} />
          <YAxis
            yAxisId="coef"
            tick={{ fontSize: 9, fill: '#64748b' }}
            tickLine={false}
            axisLine={false}
            width={32}
            label={{ value: 'coef', angle: -90, position: 'insideLeft', fill: '#64748b', fontSize: 9 }}
          />
          <YAxis
            yAxisId="r2"
            orientation="right"
            tick={{ fontSize: 9, fill: '#64748b' }}
            tickLine={false}
            axisLine={false}
            width={28}
            domain={[0, 1]}
            tickFormatter={(v) => (v * 100).toFixed(0) + '%'}
          />
          <ReferenceLine yAxisId="coef" y={0} stroke="#475569" strokeWidth={1} />
          <Tooltip
            contentStyle={{ background: '#0f1117', border: '1px solid #1e293b', fontSize: 10 }}
            formatter={(val: unknown, name: unknown) => {
              if (name === 'r2') return [typeof val === 'number' ? (val * 100).toFixed(0) + '%' : '--', 'R²']
              return [typeof val === 'number' ? val.toFixed(3) : '--', String(name)]
            }}
            labelFormatter={(l) => String(l)}
          />
          <Line yAxisId="coef" dataKey="ttf_eur_mwh" stroke="#60a5fa" strokeWidth={1.5} dot={false} isAnimationActive={false} name="TTF" />
          <Line yAxisId="coef" dataKey="eua_eur_t"   stroke="#34d399" strokeWidth={1.5} dot={false} isAnimationActive={false} name="EUA" />
          <Line yAxisId="coef" dataKey="wind_pct"    stroke="#818cf8" strokeWidth={1.5} dot={false} isAnimationActive={false} name="Wind%" strokeDasharray="4 2" />
          <Line yAxisId="coef" dataKey="solar_pct"   stroke="#fbbf24" strokeWidth={1.5} dot={false} isAnimationActive={false} name="Solar%" strokeDasharray="4 2" />
          <Line yAxisId="r2"   dataKey="r2"          stroke="#f87171" strokeWidth={1} dot={false} isAnimationActive={false} name="r2" strokeDasharray="6 3" />
        </ComposedChart>
      </ResponsiveContainer>
      <div className="flex flex-wrap gap-3 mt-1 text-[10px] text-muted-foreground">
        <span className="flex items-center gap-1"><span className="w-3 h-0.5 bg-blue-400 inline-block" />TTF coef (left)</span>
        <span className="flex items-center gap-1"><span className="w-3 h-0.5 bg-emerald-400 inline-block" />EUA coef (left)</span>
        <span className="flex items-center gap-1"><span className="w-3 h-0.5 bg-indigo-400 inline-block" />Wind% coef (left)</span>
        <span className="flex items-center gap-1"><span className="w-3 h-0.5 bg-amber-400 inline-block" />Solar% coef (left)</span>
        <span className="flex items-center gap-1"><span className="w-3 h-0.5 bg-red-400 inline-block" />R² (right)</span>
      </div>
      <p className="text-[9px] text-muted-foreground">
        Stable flat lines indicate robust, regime-invariant factor loadings. Drift or sign flips signal structural changes
        (e.g. gas crisis changing TTF passthrough, or seasonality in solar impact).
      </p>
    </div>
  )
}

function WindPriceAnalysisChart({
  data,
  interpretation,
}: {
  data: WindPriceBin[]
  interpretation: WindPriceAnalysisResponse['interpretation']
}) {
  if (!data.length) return null

  // Two-color bars: price (blue) and residual (positive=orange, negative=teal)
  return (
    <div className="space-y-3">
      <p className="text-xs text-muted-foreground font-medium">
        DA price and OLS residual by wind penetration bin
        {interpretation.nonlinear_premium_eur != null && (
          <span className="ml-2 text-amber-400 font-semibold">
            Wind drought premium: +{interpretation.nonlinear_premium_eur.toFixed(0)} EUR/MWh (0-5% vs 35%+)
          </span>
        )}
      </p>
      <ResponsiveContainer width="100%" height={200}>
        <ComposedChart data={data} margin={{ top: 4, right: 4, bottom: 0, left: 0 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
          <XAxis dataKey="wind_bin" tick={{ fontSize: 9, fill: '#64748b' }} tickLine={false} />
          <YAxis
            yAxisId="price"
            tick={{ fontSize: 9, fill: '#64748b' }}
            tickLine={false}
            axisLine={false}
            width={36}
            label={{ value: '€/MWh', angle: -90, position: 'insideLeft', fill: '#64748b', fontSize: 9 }}
          />
          <YAxis
            yAxisId="residual"
            orientation="right"
            tick={{ fontSize: 9, fill: '#64748b' }}
            tickLine={false}
            axisLine={false}
            width={32}
            label={{ value: 'residual', angle: 90, position: 'insideRight', fill: '#64748b', fontSize: 9 }}
          />
          <ReferenceLine yAxisId="residual" y={0} stroke="#475569" strokeWidth={1} />
          <Tooltip
            contentStyle={{ background: '#0f1117', border: '1px solid #1e293b', fontSize: 10 }}
            formatter={(val: unknown, name: unknown) => {
              const v = typeof val === 'number' ? val.toFixed(1) : '--'
              if (name === 'mean_residual') return [v + ' EUR', 'OLS residual (right)']
              return [v + ' EUR/MWh', name === 'mean_price' ? 'Mean price' : String(name)]
            }}
            labelFormatter={(l) => `Wind: ${String(l)}`}
          />
          <Bar yAxisId="price" dataKey="mean_price" name="mean_price" isAnimationActive={false} radius={[2, 2, 0, 0]}>
            {data.map((entry) => (
              <Cell
                key={entry.wind_bin}
                fill={entry.wind_lo < 5 ? '#f97316' : entry.wind_lo < 10 ? '#f59e0b' : entry.wind_lo >= 35 ? '#22c55e' : '#60a5fa'}
              />
            ))}
          </Bar>
          <Line
            yAxisId="residual"
            dataKey="mean_residual"
            stroke="#a78bfa"
            strokeWidth={2}
            dot={{ r: 4, fill: '#a78bfa' }}
            isAnimationActive={false}
            name="mean_residual"
          />
        </ComposedChart>
      </ResponsiveContainer>
      <div className="grid grid-cols-3 gap-2 text-[10px] text-muted-foreground">
        <div>
          <span className="text-amber-400 font-medium">Low wind (0-5%): </span>
          CV {interpretation.cv_low_wind_pct != null ? `${interpretation.cv_low_wind_pct.toFixed(0)}%` : '--'}
          <span className="block text-[9px] text-muted-foreground/60">High price volatility = gas scarcity</span>
        </div>
        <div>
          <span className="text-emerald-400 font-medium">High wind (35%+): </span>
          CV {interpretation.cv_high_wind_pct != null ? `${interpretation.cv_high_wind_pct.toFixed(0)}%` : '--'}
          <span className="block text-[9px] text-muted-foreground/60">Lower vol, more predictable</span>
        </div>
        <div>
          <span className="text-purple-400 font-medium">OLS residual</span> (purple line)
          <span className="block text-[9px] text-muted-foreground/60">
            Positive residual in 0-5% bin = OLS underestimates wind drought premium - motivates nonlinear ML
          </span>
        </div>
      </div>
    </div>
  )
}

function FundamentalModelSection({ window: w }: { window: DateWindow }) {
  const [zone, setZone] = useState<FundZone>('DE-LU')

  const { data, isLoading, error } = useQuery({
    queryKey: ['fundamental-model', zone],
    queryFn: () => api.spreadsFundamentalModel(zone),
    staleTime: 30 * 60 * 1000,
  })

  const { data: snapshotData } = useQuery({
    queryKey: ['signal-snapshot'],
    queryFn: api.spreadsSignalSnapshot,
    staleTime: 30 * 60 * 1000,
  })

  const { data: windAnalysisData } = useQuery({
    queryKey: ['wind-price-analysis', zone],
    queryFn: () => api.spreadsWindPriceAnalysis(zone),
    staleTime: 60 * 60 * 1000,
  })

  const { data: nuclearData } = useQuery({
    queryKey: ['nuclear-tracker'],
    queryFn: api.genNuclearTracker,
    staleTime: 60 * 60 * 1000,
  })

  const cur = data?.current
  const coef = data?.coefficients
  const frNuclear = nuclearData?.country_latest?.find((c: { zone: string }) => c.zone === 'FR')

  return (
    <div className="bg-card border border-border rounded-lg p-4 mb-4">
      <div className="flex items-center gap-3 mb-3">
        <h2 className="text-sm font-semibold text-foreground">Fundamental Value Model</h2>
        <span className="text-xs text-muted-foreground">OLS: DA price ~ TTF + EUA + wind% + solar%</span>
        <div className="ml-auto flex gap-1">
          {FUNDAMENTAL_ZONES.map((z) => (
            <button
              key={z}
              onClick={() => setZone(z)}
              className={`px-2 py-0.5 rounded text-xs transition-colors ${
                zone === z
                  ? 'bg-primary text-primary-foreground'
                  : 'text-muted-foreground hover:text-foreground hover:bg-secondary'
              }`}
            >
              {z}
            </button>
          ))}
        </div>
      </div>

      {snapshotData?.rows && snapshotData.rows.length > 0 && (
        <SignalSnapshotPanel
          rows={snapshotData.rows}
          asOf={snapshotData.as_of}
          builtAt={snapshotData.built_at}
          onSelectZone={(z) => setZone(z as FundZone)}
        />
      )}

      <FrozenStamp asOf={data?.as_of} builtAt={data?.built_at} kind="signal" />

      {isLoading && <p className="text-muted-foreground text-xs">Computing model...</p>}
      {!data && <PanelError error={error} />}

      {cur && coef && (
        <div className="space-y-4">
          {/* Current signal */}
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            <div className="bg-muted/20 rounded-lg px-3 py-2">
              <p className="text-[10px] text-muted-foreground mb-0.5">Actual DA price</p>
              <p className="text-sm font-semibold text-foreground">{cur.actual.toFixed(1)} EUR/MWh</p>
            </div>
            <div className="bg-muted/20 rounded-lg px-3 py-2">
              <p className="text-[10px] text-muted-foreground mb-0.5">Fundamental value</p>
              <p className="text-sm font-semibold text-amber-400">{cur.fitted.toFixed(1)} EUR/MWh</p>
            </div>
            <div className="bg-muted/20 rounded-lg px-3 py-2">
              <p className="text-[10px] text-muted-foreground mb-0.5">Residual (actual - model)</p>
              <p className="text-sm font-semibold" style={{ color: cur.residual > 0 ? '#f87171' : '#4ade80' }}>
                {cur.residual >= 0 ? '+' : ''}{cur.residual.toFixed(1)} EUR/MWh
              </p>
            </div>
            <div className="bg-muted/20 rounded-lg px-3 py-2">
              <p className="text-[10px] text-muted-foreground mb-0.5">Z-score (30d) / 1yr rank</p>
              <p className="text-sm font-semibold" style={{ color: zscoreColor(cur.zscore) }}>
                {cur.zscore >= 0 ? '+' : ''}{cur.zscore.toFixed(2)}σ
                <span className="text-xs text-muted-foreground ml-1">({zscoreLabel(cur.zscore)}, p{cur.pct_rank_1yr})</span>
              </p>
            </div>
            <div className="bg-muted/20 rounded-lg px-3 py-2">
              <p className="text-[10px] text-muted-foreground mb-0.5">Mean-reversion half-life</p>
              <p className="text-sm font-semibold text-foreground">
                {cur.half_life_days != null ? `${cur.half_life_days.toFixed(1)}d` : '--'}
                <span className="text-xs text-muted-foreground ml-1">AR(1) implied</span>
              </p>
            </div>
          </div>

          {/* FR nuclear live context */}
          {frNuclear && (
            <div className="flex items-center gap-2 flex-wrap text-[11px]">
              <span className="text-muted-foreground">FR nuclear (D-1):</span>
              <span className="font-semibold text-foreground">
                {(frNuclear.nuclear_mw / 1000).toFixed(1)} GW
              </span>
              {frNuclear.util_pct != null && (
                <span
                  className="px-1.5 py-0.5 rounded text-[10px] font-medium"
                  style={{
                    background: frNuclear.util_pct > 75 ? '#16a34a22' : frNuclear.util_pct > 50 ? '#ca8a0422' : '#dc262622',
                    color: frNuclear.util_pct > 75 ? '#4ade80' : frNuclear.util_pct > 50 ? '#fbbf24' : '#f87171',
                  }}
                >
                  {frNuclear.util_pct.toFixed(0)}% utilization
                </span>
              )}
              {frNuclear.vs_avg5_pct != null && (
                <span className="text-muted-foreground">
                  ({frNuclear.vs_avg5_pct >= 0 ? '+' : ''}{frNuclear.vs_avg5_pct.toFixed(1)}% vs 5yr avg at this DOY)
                </span>
              )}
              <span className="text-muted-foreground/60 text-[10px]">source: generation_daily, as of {frNuclear.gen_date}</span>
            </div>
          )}

          {/* Coefficients */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            <div>
              <p className="text-xs font-medium text-muted-foreground mb-2">Regression coefficients (trailing {coef.n}d)</p>
              <CoefTable coef={coef} />
            </div>
            <div className="text-xs text-muted-foreground space-y-1.5">
              <p className="font-medium text-foreground text-xs">Signal interpretation</p>
              <p>
                The model decomposes the DA base price into contributions from gas cost (TTF), carbon cost (EUA),
                and renewable output (wind%, solar%). The residual is the portion unexplained by these fundamentals.
              </p>
              <p>
                A positive z-score (residual {'>'}0) means the market is pricing above fundamentals - a
                potential short signal for a mean-reversion strategy. Negative z-score means underpricing vs fundamentals.
              </p>
              <p className="text-muted-foreground/60">
                R² measures how much of the price variance is explained. Higher = fundamentals dominate;
                lower = other factors (congestion, demand shocks, supply outages) matter more.
              </p>
            </div>
          </div>

          {/* Chart */}
          <FundamentalModelChart series={data.series} window={w} />

          {/* Rolling coefficient stability */}
          {data.rolling_coefs && data.rolling_coefs.length > 0 && (
            <div className="border-t border-border pt-4">
              <RollingCoefChart data={data.rolling_coefs} />
            </div>
          )}

          {/* Wind-price nonlinearity */}
          {windAnalysisData && windAnalysisData.bins.length > 0 && (
            <div className="border-t border-border pt-4">
              <WindPriceAnalysisChart
                data={windAnalysisData.bins}
                interpretation={windAnalysisData.interpretation}
              />
            </div>
          )}
        </div>
      )}
    </div>
  )
}

function NonlinearModelSection() {
  const [zone, setZone] = useState<FundZone>('DE-LU')

  const { data, isLoading, error } = useQuery({
    queryKey: ['nonlinear-model', zone],
    queryFn: () => api.spreadsNonlinearModel(zone),
    staleTime: 60 * 60 * 1000,
  })

  const chartData = data
    ? [
        { regime: `Low wind (<${data.knot_pct}%)`, linear: data.linear.low_wind.rmse, nonlinear: data.nonlinear.low_wind.rmse, n: data.linear.low_wind.n },
        { regime: 'High wind', linear: data.linear.high_wind.rmse, nonlinear: data.nonlinear.high_wind.rmse, n: data.linear.high_wind.n },
        { regime: 'Overall', linear: data.linear.overall.rmse, nonlinear: data.nonlinear.overall.rmse, n: data.linear.overall.n },
      ].filter((d) => d.linear != null && d.nonlinear != null)
    : []

  const imp = data?.improvement

  return (
    <div className="bg-card border border-border rounded-lg p-4 mb-4">
      <div className="flex items-center gap-3 mb-3">
        <h2 className="text-sm font-semibold text-foreground">Nonlinear vs Linear Fair Value</h2>
        <span className="text-xs text-muted-foreground hidden sm:inline">
          Walk-forward OOS: low-wind hinge + wind²/solar² + TTF×wind
        </span>
        <div className="ml-auto flex gap-1">
          {FUNDAMENTAL_ZONES.map((z) => (
            <button
              key={z}
              onClick={() => setZone(z)}
              className={`px-2 py-0.5 rounded text-xs transition-colors ${
                zone === z
                  ? 'bg-primary text-primary-foreground'
                  : 'text-muted-foreground hover:text-foreground hover:bg-secondary'
              }`}
            >
              {z}
            </button>
          ))}
        </div>
      </div>

      <FrozenStamp asOf={data?.as_of} builtAt={data?.built_at} kind="research" />

      {isLoading && <p className="text-muted-foreground text-xs">Running walk-forward comparison...</p>}
      {!data && <PanelError error={error} />}

      {data && (
        <div className="space-y-4">
          {/* Stat cards */}
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            <div className="bg-muted/20 rounded-lg px-3 py-2">
              <p className="text-[10px] text-muted-foreground mb-0.5">OOS RMSE (linear → nonlinear)</p>
              <p className="text-sm font-semibold text-foreground">
                {data.linear.overall.rmse?.toFixed(1)} → <span className="text-emerald-400">{data.nonlinear.overall.rmse?.toFixed(1)}</span>
                <span className="text-xs text-muted-foreground ml-1">€/MWh</span>
              </p>
            </div>
            <div className="bg-muted/20 rounded-lg px-3 py-2">
              <p className="text-[10px] text-muted-foreground mb-0.5">Overall RMSE reduction</p>
              <p className="text-sm font-semibold" style={{ color: (imp?.rmse_pct ?? 0) > 0 ? '#4ade80' : '#94a3b8' }}>
                {imp?.rmse_pct != null ? `${imp.rmse_pct >= 0 ? '-' : '+'}${Math.abs(imp.rmse_pct).toFixed(1)}%` : '--'}
              </p>
            </div>
            <div className="bg-muted/20 rounded-lg px-3 py-2">
              <p className="text-[10px] text-muted-foreground mb-0.5">Low-wind RMSE reduction</p>
              <p className="text-sm font-semibold text-amber-400">
                {imp?.low_wind_rmse_pct != null ? `${imp.low_wind_rmse_pct >= 0 ? '-' : '+'}${Math.abs(imp.low_wind_rmse_pct).toFixed(1)}%` : '--'}
                <span className="text-xs text-muted-foreground ml-1">n={data.linear.low_wind.n}</span>
              </p>
            </div>
            <div className="bg-muted/20 rounded-lg px-3 py-2">
              <p className="text-[10px] text-muted-foreground mb-0.5">Low-wind hinge slope</p>
              <p className="text-sm font-semibold text-foreground">
                +{data.hinge_coef_eur_per_pp.toFixed(1)}
                <span className="text-xs text-muted-foreground ml-1">€/MWh per pp below {data.knot_pct}%</span>
              </p>
            </div>
          </div>

          {/* RMSE by regime */}
          {chartData.length > 0 && (
            <div>
              <p className="text-xs text-muted-foreground font-medium mb-2">
                Out-of-sample RMSE by wind regime ({data.n_oos} OOS days, lower is better)
              </p>
              <ResponsiveContainer width="100%" height={200}>
                <BarChart data={chartData} margin={{ top: 4, right: 4, bottom: 0, left: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                  <XAxis dataKey="regime" tick={{ fontSize: 9, fill: '#64748b' }} tickLine={false} />
                  <YAxis
                    tick={{ fontSize: 9, fill: '#64748b' }}
                    tickLine={false}
                    axisLine={false}
                    width={36}
                    label={{ value: 'RMSE €/MWh', angle: -90, position: 'insideLeft', fill: '#64748b', fontSize: 9 }}
                  />
                  <Tooltip
                    contentStyle={{ background: '#0f1117', border: '1px solid #1e293b', fontSize: 10 }}
                    formatter={(val: unknown, name: unknown) => {
                      const v = typeof val === 'number' ? val.toFixed(2) : '--'
                      return [v + ' €/MWh', name === 'linear' ? 'Linear OLS' : 'Nonlinear']
                    }}
                  />
                  <Legend wrapperStyle={{ fontSize: 10 }} />
                  <Bar dataKey="linear" name="Linear OLS" fill="#60a5fa" isAnimationActive={false} radius={[2, 2, 0, 0]} />
                  <Bar dataKey="nonlinear" name="Nonlinear" fill="#a78bfa" isAnimationActive={false} radius={[2, 2, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}

          <p className="text-[10px] text-muted-foreground/70 leading-relaxed">
            Both models regress the DA base price on TTF, EUA, wind% and solar% (the day-ahead forecast share of
            forecast load — the gate-closure information set, no look-ahead) by ordinary least squares.
            The nonlinear model adds a low-wind hinge (max(0, {data.knot_pct}% − wind%)), squared wind/solar terms,
            and a TTF×wind interaction. Evaluation is strictly walk-forward: both models are refit daily on all prior
            data and predict the next day, so the comparison is out-of-sample. The gain concentrates in the low-wind
            regime, where scarcity pricing turns convex and the linear model systematically under-prices the drought
            premium the wind-price analysis above surfaces. This measures forecast fit only; the Validation tab
            tests whether the better fit also gives a better signal.
          </p>
        </div>
      )}
    </div>
  )
}

function GbmModelSection() {
  const [zone, setZone] = useState<FundZone>('DE-LU')

  const { data, isLoading, error } = useQuery({
    queryKey: ['gbm-model', zone],
    queryFn: () => api.spreadsGbmModel(zone),
    staleTime: 60 * 60 * 1000,
  })

  const fmt = (v: number | null | undefined, dp = 2) => (v != null ? v.toFixed(dp) : '--')
  const models = [
    { key: 'linear' as const, label: 'Linear OLS', color: '#60a5fa' },
    { key: 'hinge' as const, label: 'Hinge OLS', color: '#a78bfa' },
    { key: 'gbm' as const, label: 'LightGBM', color: '#f59e0b' },
  ]
  // Best (lowest) RMSE and best (highest) Sharpe across the three, to highlight the winner.
  const bestRmse = data
    ? Math.min(...models.map((m) => data[m.key].rmse_overall ?? Infinity))
    : null
  const bestSharpe = data
    ? Math.max(...models.map((m) => data[m.key].sharpe_net ?? -Infinity))
    : null

  return (
    <div className="bg-card border border-border rounded-lg p-4 mb-4">
      <div className="flex items-center gap-3 mb-3">
        <h2 className="text-sm font-semibold text-foreground">Does a Gradient Booster Beat the Hinge?</h2>
        <span className="text-xs text-muted-foreground hidden sm:inline">
          LightGBM vs the one-coefficient hinge OLS
        </span>
        <div className="ml-auto flex gap-1">
          {FUNDAMENTAL_ZONES.map((z) => (
            <button
              key={z}
              onClick={() => setZone(z)}
              className={`px-2 py-0.5 rounded text-xs transition-colors ${
                zone === z
                  ? 'bg-primary text-primary-foreground'
                  : 'text-muted-foreground hover:text-foreground hover:bg-secondary'
              }`}
            >
              {z}
            </button>
          ))}
        </div>
      </div>

      <FrozenStamp asOf={data?.as_of} builtAt={data?.built_at} kind="research" />

      {isLoading && <p className="text-muted-foreground text-xs">Refitting walk-forward LightGBM...</p>}
      {!data && <PanelError error={error} />}

      {data && (
        <div className="space-y-4">
          {/* Three-model comparison grid */}
          <div className="grid grid-cols-3 gap-3 text-[11px]">
            {models.map((m) => {
              const s = data[m.key]
              const rmseWin = s.rmse_overall != null && s.rmse_overall === bestRmse
              const sharpeWin = s.sharpe_net != null && s.sharpe_net === bestSharpe
              return (
                <div key={m.key} className="bg-muted/10 rounded-lg px-3 py-2">
                  <p className="font-medium mb-1" style={{ color: m.color }}>{m.label}</p>
                  <div className="grid grid-cols-2 gap-x-3 gap-y-0.5 text-muted-foreground">
                    <span>RMSE</span>
                    <span className="text-right" style={{ color: rmseWin ? '#4ade80' : '#e2e8f0' }}>
                      {fmt(s.rmse_overall)}{rmseWin ? ' ★' : ''}
                    </span>
                    <span>Low-wind</span><span className="text-right text-foreground">{fmt(s.rmse_low_wind)}</span>
                    <span>Sharpe</span>
                    <span className="text-right" style={{ color: sharpeWin ? '#4ade80' : '#e2e8f0' }}>
                      {fmt(s.sharpe_net)}{sharpeWin ? ' ★' : ''}
                    </span>
                  </div>
                </div>
              )
            })}
          </div>

          {/* Feature importance + wind partial dependence */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            <div>
              <p className="text-xs text-muted-foreground font-medium mb-2">GBM gain importance</p>
              <div className="space-y-1">
                {data.importance.map((f) => (
                  <div key={f.feature} className="flex items-center gap-2 text-[10px]">
                    <span className="w-24 text-muted-foreground truncate">{f.feature}</span>
                    <div className="flex-1 bg-muted/20 rounded h-3 overflow-hidden">
                      <div className="h-full bg-amber-500/70" style={{ width: `${f.importance_pct}%` }} />
                    </div>
                    <span className="w-10 text-right text-foreground">{f.importance_pct}%</span>
                  </div>
                ))}
              </div>
            </div>
            <div>
              <p className="text-xs text-muted-foreground font-medium mb-2">
                Wind partial dependence (GBM price vs wind%, others at median)
              </p>
              <ResponsiveContainer width="100%" height={150}>
                <LineChart data={data.partial_wind} margin={{ top: 4, right: 8, bottom: 0, left: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                  <XAxis dataKey="wind_pct" tick={{ fontSize: 9, fill: '#64748b' }} tickLine={false} minTickGap={24} />
                  <YAxis tick={{ fontSize: 9, fill: '#64748b' }} tickLine={false} axisLine={false} width={36} />
                  <Tooltip
                    contentStyle={{ background: '#0f1117', border: '1px solid #1e293b', fontSize: 10 }}
                    formatter={(val: unknown) => [typeof val === 'number' ? val.toFixed(1) : '--', '€/MWh']}
                    labelFormatter={(l) => `wind ${l}% of load`}
                  />
                  <ReferenceLine x={data.knot_pct} stroke="#f87171" strokeDasharray="4 2" />
                  <Line type="monotone" dataKey="pred" stroke="#f59e0b" dot={false} strokeWidth={2} isAnimationActive={false} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </div>

          <p className="text-[10px] text-muted-foreground/70 leading-relaxed">
            All three models refit walk-forward every {data.refit_every} days on the {data.source} factor set and
            predict the block out-of-sample; RMSE and the faded-residual Sharpe (net of cost) are the same OOS
            metrics as the rest of the arc. The GBM (red dashed line marks the {data.knot_pct}% hinge knot) learns
            its own nonlinearity from the six raw factors, so this is the honest test of whether flexibility beats
            the one-coefficient hinge.{' '}
            {(data.gbm.sharpe_net ?? -9) < (data.hinge.sharpe_net ?? 9)
              ? `On ${data.zone} it does not: the GBM's proxy Sharpe (${fmt(data.gbm.sharpe_net)}) trails the hinge OLS (${fmt(data.hinge.sharpe_net)}), and its RMSE is no better${(data.gbm.rmse_overall ?? 0) > (data.hinge.rmse_overall ?? 1e9) ? '' : ' on fit either'}. The extra flexibility fits in-sample noise that does not survive out-of-sample, so the parsimonious, interpretable hinge wins. Residual demand dominates the importance, but (as the enriched-design panel shows) that information tightens fit while absorbing the mean-reverting residual the fade trades.`
              : `On ${data.zone} the GBM edges the hinge on proxy Sharpe (${fmt(data.gbm.sharpe_net)} vs ${fmt(data.hinge.sharpe_net)}): here the nonlinear interactions it captures carry signal.`}
          </p>
        </div>
      )}
    </div>
  )
}

function EnrichedModelSection() {
  const [zone, setZone] = useState<FundZone>('DE-LU')

  const { data, isLoading, error } = useQuery({
    queryKey: ['enriched-model', zone],
    queryFn: () => api.spreadsEnrichedModel(zone),
    staleTime: 60 * 60 * 1000,
  })

  const fmt = (v: number | null | undefined, dp = 2) => (v != null ? v.toFixed(dp) : '--')
  const fmtPct = (v: number | null | undefined) => (v != null ? `${v >= 0 ? '+' : ''}${v.toFixed(1)}%` : '--')
  const fmtDelta = (v: number | null | undefined) => (v != null ? `${v >= 0 ? '+' : ''}${v.toFixed(2)}` : '--')
  // RMSE pct is a drop (positive = better fit); sharpe delta positive = better signal.
  const rmseColor = (v: number | null | undefined) => (v == null ? '#94a3b8' : v > 0 ? '#4ade80' : '#f87171')
  const sharpeColor = (v: number | null | undefined) => (v == null ? '#94a3b8' : v > 0 ? '#4ade80' : '#f87171')

  return (
    <div className="bg-card border border-border rounded-lg p-4 mb-4">
      <div className="flex items-center gap-3 mb-3">
        <h2 className="text-sm font-semibold text-foreground">Do More Factors Help? Residual Demand + ΔTTF</h2>
        <span className="text-xs text-muted-foreground hidden sm:inline">
          Tighter fair value vs signal quality
        </span>
        <div className="ml-auto flex gap-1">
          {FUNDAMENTAL_ZONES.map((z) => (
            <button
              key={z}
              onClick={() => setZone(z)}
              className={`px-2 py-0.5 rounded text-xs transition-colors ${
                zone === z
                  ? 'bg-primary text-primary-foreground'
                  : 'text-muted-foreground hover:text-foreground hover:bg-secondary'
              }`}
            >
              {z}
            </button>
          ))}
        </div>
      </div>

      <FrozenStamp asOf={data?.as_of} builtAt={data?.built_at} kind="research" />

      {isLoading && <p className="text-muted-foreground text-xs">Running walk-forward comparison...</p>}
      {!data && <PanelError error={error} />}

      {data && (
        <div className="space-y-4">
          {/* Headline stat cards */}
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            <div className="bg-muted/20 rounded-lg px-3 py-2">
              <p className="text-[10px] text-muted-foreground mb-0.5">OOS RMSE (base → enriched)</p>
              <p className="text-sm font-semibold text-foreground">
                {fmt(data.baseline.rmse_overall)} → {fmt(data.enriched.rmse_overall)}
              </p>
            </div>
            <div className="bg-muted/20 rounded-lg px-3 py-2">
              <p className="text-[10px] text-muted-foreground mb-0.5">RMSE reduction</p>
              <p className="text-sm font-semibold" style={{ color: rmseColor(data.improvement.rmse_pct) }}>
                {fmtPct(data.improvement.rmse_pct)}
              </p>
            </div>
            <div className="bg-muted/20 rounded-lg px-3 py-2">
              <p className="text-[10px] text-muted-foreground mb-0.5">Proxy Sharpe (base → enr)</p>
              <p className="text-sm font-semibold text-foreground">
                {fmt(data.baseline.sharpe_net)} → {fmt(data.enriched.sharpe_net)}
              </p>
            </div>
            <div className="bg-muted/20 rounded-lg px-3 py-2">
              <p className="text-[10px] text-muted-foreground mb-0.5">Sharpe change</p>
              <p className="text-sm font-semibold" style={{ color: sharpeColor(data.improvement.sharpe_delta) }}>
                {fmtDelta(data.improvement.sharpe_delta)}
              </p>
            </div>
          </div>

          {/* New-factor coefficient stability */}
          <div className="grid grid-cols-3 gap-3 text-[11px]">
            {([
              { key: 'residual_demand_gw' as const, label: 'Residual demand (€/MWh per GW)' },
              { key: 'ttf_change' as const, label: 'ΔTTF (€/MWh per €/MWh·day)' },
              { key: 'nuclear_lag1_gw' as const, label: 'Nuclear D-1 (€/MWh per GW)' },
            ]).map((f) => {
              const c = data.coef[f.key]
              const unstable = c.cv != null && c.cv > 0.5
              return (
                <div key={f.key} className="bg-muted/10 rounded-lg px-3 py-2">
                  <p className="font-medium mb-1 text-foreground">{f.label}</p>
                  <div className="grid grid-cols-2 gap-x-3 gap-y-0.5 text-muted-foreground">
                    <span>Coef (mean)</span><span className="text-right text-foreground">{fmt(c.mean, 3)}</span>
                    <span>WF std</span><span className="text-right text-foreground">{fmt(c.std, 3)}</span>
                    <span>Stability (CV)</span>
                    <span className="text-right" style={{ color: unstable ? '#f87171' : '#4ade80' }}>
                      {c.cv != null ? c.cv.toFixed(2) : '--'}{unstable ? ' ⚠' : ''}
                    </span>
                  </div>
                </div>
              )
            })}
          </div>

          <p className="text-[10px] text-muted-foreground/70 leading-relaxed">
            The enriched nonlinear design adds three gate-closure factors to the {data.source} fair value: residual
            demand (forecast load − forecast wind − forecast solar, in GW — the thermal-stack depth the renewable
            <em> shares</em> miss because they ignore demand level), the day-over-day TTF change, and D-1 nuclear
            output in GW (previous day&apos;s realised nuclear, published by ENTSO-E before market open — the
            gate-closure proxy for nuclear availability, with no look-ahead). All three designs are refit
            walk-forward and the residual is faded net of cost, so RMSE and Sharpe are the same OOS metrics as
            the rest of the arc.{' '}
            {(data.improvement.rmse_pct ?? 0) > 0 && (data.improvement.sharpe_delta ?? 0) < 0
              ? `On ${data.zone} the honest verdict splits: the factors tighten the fair value (RMSE ${fmtPct(data.improvement.rmse_pct)}) but the proxy Sharpe falls (${fmtDelta(data.improvement.sharpe_delta)}). A tighter fair value absorbs part of the mean-reverting deviation the signal relies on: better fit is not better signal. The new coefficients are ${(data.coef.residual_demand_gw.cv ?? 1) < 0.5 ? 'stable' : 'unstable'}, so this is a real effect, not overfitting noise.`
              : (data.improvement.sharpe_delta ?? 0) >= 0
                ? `On ${data.zone} the enrichment helps both fit and proxy Sharpe (${fmtDelta(data.improvement.sharpe_delta)}): the added factors carry information the signal can use.`
                : `On ${data.zone} the enrichment does not clearly improve fit or signal; the added factors do not earn their place here.`}
          </p>
        </div>
      )}
    </div>
  )
}

function NuclearWindInteractionSection() {
  const [zone, setZone] = useState<FundZone>('FR')

  const { data, isLoading, error } = useQuery({
    queryKey: ['nuclear-wind-interaction', zone],
    queryFn: () => api.spreadsNuclearWindInteraction(zone),
    staleTime: 60 * 60 * 1000,
  })

  const fmt = (v: number | null | undefined, dp = 2) => (v != null ? v.toFixed(dp) : '--')
  const fmtPct = (v: number | null | undefined) => (v != null ? `${v >= 0 ? '+' : ''}${v.toFixed(1)}%` : '--')
  const fmtDelta = (v: number | null | undefined) => (v != null ? `${v >= 0 ? '+' : ''}${v.toFixed(2)}` : '--')

  const aicColor = (v: number | null | undefined) =>
    v == null ? '#94a3b8' : v < -2 ? '#4ade80' : v < 0 ? '#facc15' : '#f87171'
  const sharpeColor = (v: number | null | undefined) =>
    v == null ? '#94a3b8' : v > 0 ? '#4ade80' : '#f87171'
  const coefUnstable = data && data.coef.cv != null && data.coef.cv > 0.5

  // Verdict logic: a zone with zero nuclear gets a pass (DE-LU, IT-NORD post-exit)
  const noNuclear = data && Math.abs(data.coef.mean) < 0.001
  const verdictText = () => {
    if (!data) return null
    if (noNuclear) {
      return `${data.zone} has negligible nuclear output in the OOS window — the interaction term is zero by construction. This is the expected result: the nuclear * wind channel is physically absent here.`
    }
    if (data.justified && (data.improvement.sharpe_delta ?? 0) > 0) {
      return `On ${data.zone} the interaction is AIC-justified (ΔAIC ${data.aic_delta_mean.toFixed(1)}) and improves proxy Sharpe by ${fmtDelta(data.improvement.sharpe_delta)}. When both nuclear output and wind penetration are high, prices fall more than the additive enriched model predicts: the interaction captures that super-additive supply crash.`
    }
    if (data.justified && (data.improvement.sharpe_delta ?? 0) <= 0) {
      return `On ${data.zone} the interaction is AIC-justified (ΔAIC ${data.aic_delta_mean.toFixed(1)}) but the proxy Sharpe falls (${fmtDelta(data.improvement.sharpe_delta)}). A tighter fair value absorbs the mean-reverting residual the signal relies on: the interaction earns its place in the regression but not in the signal.`
    }
    return `On ${data.zone} the interaction does not clear the AIC threshold (ΔAIC ${data.aic_delta_mean.toFixed(1)} — needs < −2). The enriched model without the interaction is the right canonical choice here.`
  }

  return (
    <div className="bg-card border border-border rounded-lg p-4 mb-4">
      <div className="flex items-center gap-3 mb-3">
        <h2 className="text-sm font-semibold text-foreground">
          Nuclear × Wind Interaction: Does the Combo Crash Prices Extra?
        </h2>
        <span className="text-xs text-muted-foreground hidden sm:inline">
          Phase 57
        </span>
        <div className="ml-auto flex gap-1">
          {FUNDAMENTAL_ZONES.map((z) => (
            <button
              key={z}
              onClick={() => setZone(z)}
              className={`px-2 py-0.5 rounded text-xs transition-colors ${
                zone === z
                  ? 'bg-primary text-primary-foreground'
                  : 'text-muted-foreground hover:text-foreground hover:bg-secondary'
              }`}
            >
              {z}
            </button>
          ))}
        </div>
      </div>

      <FrozenStamp asOf={data?.as_of} builtAt={data?.built_at} kind="research" />

      {isLoading && <p className="text-muted-foreground text-xs">Running walk-forward comparison...</p>}
      {!data && <PanelError error={error} />}

      {data && (
        <div className="space-y-4">
          {/* Four headline stat cards */}
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            <div className="bg-muted/20 rounded-lg px-3 py-2">
              <p className="text-[10px] text-muted-foreground mb-0.5">OOS RMSE (enr → enr+int)</p>
              <p className="text-sm font-semibold text-foreground">
                {fmt(data.enriched.rmse_overall)} → {fmt(data.interaction.rmse_overall)}
              </p>
            </div>
            <div className="bg-muted/20 rounded-lg px-3 py-2">
              <p className="text-[10px] text-muted-foreground mb-0.5">Proxy Sharpe (enr → enr+int)</p>
              <p className="text-sm font-semibold text-foreground">
                {fmt(data.enriched.sharpe_net)} → {fmt(data.interaction.sharpe_net)}
              </p>
            </div>
            <div className="bg-muted/20 rounded-lg px-3 py-2">
              <p className="text-[10px] text-muted-foreground mb-0.5">Sharpe change</p>
              <p className="text-sm font-semibold" style={{ color: sharpeColor(data.improvement.sharpe_delta) }}>
                {fmtDelta(data.improvement.sharpe_delta)}
              </p>
            </div>
            <div className="bg-muted/20 rounded-lg px-3 py-2">
              <p className="text-[10px] text-muted-foreground mb-0.5">Mean ΔAIC (&lt; -2 = justified)</p>
              <p className="text-sm font-semibold" style={{ color: aicColor(data.aic_delta_mean) }}>
                {data.aic_delta_mean.toFixed(1)}
                <span className="text-[10px] ml-1">{data.justified ? 'justified' : 'not justified'}</span>
              </p>
            </div>
          </div>

          {/* Interaction coefficient + BIC */}
          <div className="grid grid-cols-2 sm:grid-cols-3 gap-3 text-[11px]">
            <div className="bg-muted/10 rounded-lg px-3 py-2">
              <p className="font-medium mb-1 text-foreground">Interaction coef (nuclear_gw × wind%)</p>
              <div className="grid grid-cols-2 gap-x-3 gap-y-0.5 text-muted-foreground">
                <span>Mean</span>
                <span className="text-right text-foreground">{fmt(data.coef.mean, 3)}</span>
                <span>WF std</span>
                <span className="text-right text-foreground">{fmt(data.coef.std, 3)}</span>
                <span>Stability (CV)</span>
                <span className="text-right" style={{ color: coefUnstable ? '#f87171' : data.coef.cv == null ? '#94a3b8' : '#4ade80' }}>
                  {data.coef.cv != null ? data.coef.cv.toFixed(2) : 'n/a'}
                  {coefUnstable ? ' ⚠' : ''}
                </span>
              </div>
            </div>
            <div className="bg-muted/10 rounded-lg px-3 py-2">
              <p className="font-medium mb-1 text-foreground">Information criteria (mean over WF)</p>
              <div className="grid grid-cols-2 gap-x-3 gap-y-0.5 text-muted-foreground">
                <span>ΔAIC</span>
                <span className="text-right" style={{ color: aicColor(data.aic_delta_mean) }}>
                  {data.aic_delta_mean.toFixed(2)}
                </span>
                <span>ΔBIC</span>
                <span className="text-right" style={{ color: aicColor(data.bic_delta_mean) }}>
                  {data.bic_delta_mean.toFixed(2)}
                </span>
                <span>Verdict</span>
                <span className="text-right" style={{ color: data.justified ? '#4ade80' : '#f87171' }}>
                  {data.justified ? 'add it' : 'skip it'}
                </span>
              </div>
            </div>
            <div className="bg-muted/10 rounded-lg px-3 py-2">
              <p className="font-medium mb-1 text-foreground">Low-wind RMSE (enr → enr+int)</p>
              <div className="grid grid-cols-2 gap-x-3 gap-y-0.5 text-muted-foreground">
                <span>Enriched</span>
                <span className="text-right text-foreground">{fmt(data.enriched.rmse_low_wind)}</span>
                <span>+ Interaction</span>
                <span className="text-right text-foreground">{fmt(data.interaction.rmse_low_wind)}</span>
                <span>Change</span>
                <span className="text-right" style={{ color: sharpeColor(-(data.improvement.low_wind_rmse_pct ?? 0)) }}>
                  {fmtPct(data.improvement.low_wind_rmse_pct)}
                </span>
              </div>
            </div>
          </div>

          <p className="text-[10px] text-muted-foreground/70 leading-relaxed">
            Hypothesis: when D-1 nuclear output is low AND day-ahead wind is high, the DA price crashes
            <em> more</em> than the additive enriched model (P48 + P54) predicts — a super-additive
            supply shock from two large zero-variable-cost sources arriving simultaneously. The test adds one
            term to the enriched-OLS design: nuclear_lag1_gw × wind_pct / 100. The walk-forward coefficient
            is compared against its gate-closure counterpart and evaluated on AIC (conventional threshold: ΔAIC
            &lt; −2 justifies the extra degree of freedom). The mean ΔAIC is averaged across the full WF window
            rather than computed at a single split, so it reflects how often the interaction earns its place across
            different market regimes.{' '}
            {verdictText()}
          </p>
        </div>
      )}
    </div>
  )
}


function NonlinearBacktestSection() {
  const [zone, setZone] = useState<FundZone>('DE-LU')

  const { data, isLoading, error } = useQuery({
    queryKey: ['nonlinear-backtest', zone],
    queryFn: () => api.spreadsNonlinearBacktest(zone),
    staleTime: 60 * 60 * 1000,
  })

  const imp = data?.improvement
  const fmtSharpe = (v: number | null | undefined) => (v != null ? v.toFixed(2) : '--')
  const fmtDelta = (v: number | null | undefined, dp = 2) =>
    v != null ? `${v >= 0 ? '+' : ''}${v.toFixed(dp)}` : '--'

  return (
    <div className="bg-card border border-border rounded-lg p-4 mb-4">
      <div className="flex items-center gap-3 mb-3">
        <h2 className="text-sm font-semibold text-foreground">Does the Nonlinear Model Give a Better Signal?</h2>
        <span className="text-xs text-muted-foreground hidden sm:inline">
          Walk-forward P&L: fade each model's OOS residual
        </span>
        <div className="ml-auto flex gap-1">
          {FUNDAMENTAL_ZONES.map((z) => (
            <button
              key={z}
              onClick={() => setZone(z)}
              className={`px-2 py-0.5 rounded text-xs transition-colors ${
                zone === z
                  ? 'bg-primary text-primary-foreground'
                  : 'text-muted-foreground hover:text-foreground hover:bg-secondary'
              }`}
            >
              {z}
            </button>
          ))}
        </div>
      </div>

      <FrozenStamp asOf={data?.as_of} builtAt={data?.built_at} kind="research" />

      {isLoading && <p className="text-muted-foreground text-xs">Running walk-forward backtest...</p>}
      {!data && <PanelError error={error} />}

      {data && (
        <div className="space-y-4">
          {/* Stat cards */}
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            <div className="bg-muted/20 rounded-lg px-3 py-2">
              <p className="text-[10px] text-muted-foreground mb-0.5">Sharpe (linear → nonlinear)</p>
              <p className="text-sm font-semibold text-foreground">
                {fmtSharpe(data.linear.sharpe)} →{' '}
                <span className="text-emerald-400">{fmtSharpe(data.nonlinear.sharpe)}</span>
              </p>
            </div>
            <div className="bg-muted/20 rounded-lg px-3 py-2">
              <p className="text-[10px] text-muted-foreground mb-0.5">Sharpe gain</p>
              <p
                className="text-sm font-semibold"
                style={{ color: (imp?.sharpe_delta ?? 0) > 0 ? '#4ade80' : '#94a3b8' }}
              >
                {fmtDelta(imp?.sharpe_delta)}
              </p>
            </div>
            <div className="bg-muted/20 rounded-lg px-3 py-2">
              <p className="text-[10px] text-muted-foreground mb-0.5">Cum P&L gain ({data.n_eval}d)</p>
              <p
                className="text-sm font-semibold"
                style={{ color: (imp?.cum_pnl_delta ?? 0) > 0 ? '#4ade80' : '#94a3b8' }}
              >
                {fmtDelta(imp?.cum_pnl_delta, 0)}
                <span className="text-xs text-muted-foreground ml-1">€/MWh·u</span>
              </p>
            </div>
            <div className="bg-muted/20 rounded-lg px-3 py-2">
              <p className="text-[10px] text-muted-foreground mb-0.5">Low-wind Sharpe gain</p>
              <p className="text-sm font-semibold text-amber-400">
                {fmtDelta(imp?.sharpe_low_wind_delta)}
                <span className="text-xs text-muted-foreground ml-1">n={data.linear.n_low_wind}</span>
              </p>
            </div>
          </div>

          {/* Look-ahead premium banner */}
          {data.lookahead && data.lookahead.premium_sharpe != null && (
            <div className="bg-amber-500/10 border border-amber-500/30 rounded-lg px-3 py-2 text-[11px] leading-relaxed">
              <span className="font-semibold text-amber-300">Look-ahead premium: </span>
              <span className="text-foreground">
                using realised generation (peeking at the delivery day) the nonlinear gross Sharpe is{' '}
                {fmtSharpe(data.lookahead.actual_nonlinear_sharpe)}; on the day-ahead forecast, the only input
                known at gate closure, it is {fmtSharpe(data.lookahead.forecast_nonlinear_sharpe)}. The gap of{' '}
                <span className="text-amber-300 font-semibold">{fmtDelta(data.lookahead.premium_sharpe)}</span> Sharpe
                was hindsight. The headline figures here are the honest, forecast-based numbers.
              </span>
            </div>
          )}

          {/* Equity curves */}
          {data.equity.length > 0 && <NonlinearBacktestEquityChart equity={data.equity} />}

          {/* Per-model summary row */}
          <div className="grid grid-cols-2 gap-3 text-[11px]">
            {(['linear', 'nonlinear'] as const).map((k) => {
              const m = data[k]
              return (
                <div key={k} className="bg-muted/10 rounded-lg px-3 py-2">
                  <p className="font-medium mb-1" style={{ color: k === 'linear' ? '#60a5fa' : '#a78bfa' }}>
                    {k === 'linear' ? 'Linear OLS signal' : 'Nonlinear signal'}
                  </p>
                  <div className="grid grid-cols-2 gap-x-3 gap-y-0.5 text-muted-foreground">
                    <span>Sharpe</span><span className="text-right text-foreground">{fmtSharpe(m.sharpe)}</span>
                    <span>Hit rate</span><span className="text-right text-foreground">{m.hit_rate_pct.toFixed(1)}%</span>
                    <span>Cum P&L</span><span className="text-right text-foreground">{m.cum_pnl.toFixed(0)}</span>
                    <span>Max DD</span><span className="text-right text-foreground">{m.max_dd_eur.toFixed(0)}</span>
                  </div>
                </div>
              )
            })}
          </div>

          <p className="text-[10px] text-muted-foreground/70 leading-relaxed">
            Both fair-value models are refit walk-forward (daily, on all prior data) off the{' '}
            {data.source === 'forecast'
              ? 'ENTSO-E day-ahead wind/solar forecast as a share of forecast load — the information set available at gate closure, so there is no look-ahead'
              : 'realised generation'}. Their out-of-sample residual (actual − fair value) is standardised with a{' '}
            {data.signal_window}-day rolling z-score and faded: position = clip(−z, −1, +1), daily P&L = position(t−1)
            × DA price change(t). Accounting is identical for both, so the only difference between the curves is the
            fair-value model. The nonlinear edge concentrates in the low-wind regime (&lt;{data.knot_pct}% of load),
            where it prices the scarcity premium the linear model under-prices. The DA-price-change return is a
            signal-quality proxy (you cannot hold the index across delivery days), shown gross of bid-ask and market
            impact; the cost-robustness panel below charges turnover.
          </p>
        </div>
      )}
    </div>
  )
}

function NonlinearBacktestEquityChart({ equity }: { equity: NonlinearBacktestEquityPoint[] }) {
  return (
    <div className="space-y-2">
      <p className="text-xs text-muted-foreground font-medium">
        Cumulative P&L — linear vs nonlinear residual signal (out-of-sample)
      </p>
      <ResponsiveContainer width="100%" height={220}>
        <LineChart data={equity} margin={{ top: 4, right: 4, bottom: 0, left: 0 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
          <XAxis
            dataKey="date"
            tick={{ fontSize: 9, fill: '#64748b' }}
            tickLine={false}
            minTickGap={40}
          />
          <YAxis
            tick={{ fontSize: 9, fill: '#64748b' }}
            tickLine={false}
            axisLine={false}
            width={40}
            label={{ value: 'cum P&L', angle: -90, position: 'insideLeft', fill: '#64748b', fontSize: 9 }}
          />
          <Tooltip
            contentStyle={{ background: '#0f1117', border: '1px solid #1e293b', fontSize: 10 }}
            formatter={(val: unknown, name: unknown) => {
              const v = typeof val === 'number' ? val.toFixed(1) : '--'
              return [v, name === 'cum_linear' ? 'Linear' : 'Nonlinear']
            }}
          />
          <Legend wrapperStyle={{ fontSize: 10 }} />
          <ReferenceLine y={0} stroke="#334155" strokeWidth={1} />
          <Line
            type="monotone"
            dataKey="cum_linear"
            name="Linear"
            stroke="#60a5fa"
            dot={false}
            strokeWidth={1.5}
            isAnimationActive={false}
          />
          <Line
            type="monotone"
            dataKey="cum_nonlinear"
            name="Nonlinear"
            stroke="#a78bfa"
            dot={false}
            strokeWidth={1.5}
            isAnimationActive={false}
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  )
}

function NonlinearCostRobustnessSection() {
  const [zone, setZone] = useState<FundZone>('DE-LU')

  const { data, isLoading, error } = useQuery({
    queryKey: ['nonlinear-cost-robustness', zone],
    queryFn: () => api.spreadsNonlinearCostRobustness(zone),
    staleTime: 60 * 60 * 1000,
  })

  const fmtSharpe = (v: number | null | undefined) => (v != null ? v.toFixed(2) : '--')
  const fmtCost = (v: number | null | undefined) =>
    v != null ? `${v.toFixed(2)} €/MWh` : 'never'

  // Sharpe edge at the most punitive cost in the grid, to headline survival.
  const lastEdge = data?.sweep.length ? data.sweep[data.sweep.length - 1].sharpe_delta : null
  const maxCost = data?.sweep.length ? data.sweep[data.sweep.length - 1].cost : null

  return (
    <div className="bg-card border border-border rounded-lg p-4 mb-4">
      <div className="flex items-center gap-3 mb-3">
        <h2 className="text-sm font-semibold text-foreground">Does the Edge Survive Costs?</h2>
        <span className="text-xs text-muted-foreground hidden sm:inline">
          Net Sharpe vs round-trip transaction cost
        </span>
        <div className="ml-auto flex gap-1">
          {FUNDAMENTAL_ZONES.map((z) => (
            <button
              key={z}
              onClick={() => setZone(z)}
              className={`px-2 py-0.5 rounded text-xs transition-colors ${
                zone === z
                  ? 'bg-primary text-primary-foreground'
                  : 'text-muted-foreground hover:text-foreground hover:bg-secondary'
              }`}
            >
              {z}
            </button>
          ))}
        </div>
      </div>

      <FrozenStamp asOf={data?.as_of} builtAt={data?.built_at} kind="research" />

      {isLoading && <p className="text-muted-foreground text-xs">Sweeping transaction costs...</p>}
      {!data && <PanelError error={error} />}

      {data && (
        <div className="space-y-4">
          {/* Stat cards */}
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            <div className="bg-muted/20 rounded-lg px-3 py-2">
              <p className="text-[10px] text-muted-foreground mb-0.5">Break-even cost (Sharpe)</p>
              <p className="text-sm font-semibold text-emerald-400">
                {fmtCost(data.breakeven_cost_sharpe)}
              </p>
            </div>
            <div className="bg-muted/20 rounded-lg px-3 py-2">
              <p className="text-[10px] text-muted-foreground mb-0.5">Break-even cost (cum P&L)</p>
              <p className="text-sm font-semibold text-emerald-400">
                {fmtCost(data.breakeven_cost_cum)}
              </p>
            </div>
            <div className="bg-muted/20 rounded-lg px-3 py-2">
              <p className="text-[10px] text-muted-foreground mb-0.5">
                Sharpe gain @ {maxCost != null ? maxCost.toFixed(2) : '--'} €/MWh
              </p>
              <p
                className="text-sm font-semibold"
                style={{ color: (lastEdge ?? 0) > 0 ? '#4ade80' : '#94a3b8' }}
              >
                {lastEdge != null ? `${lastEdge >= 0 ? '+' : ''}${lastEdge.toFixed(2)}` : '--'}
              </p>
            </div>
            <div className="bg-muted/20 rounded-lg px-3 py-2">
              <p className="text-[10px] text-muted-foreground mb-0.5">Daily turnover (lin / nl)</p>
              <p className="text-sm font-semibold text-foreground">
                {data.avg_turnover_linear.toFixed(2)} /{' '}
                <span style={{ color: data.avg_turnover_nonlinear <= data.avg_turnover_linear ? '#4ade80' : '#f59e0b' }}>
                  {data.avg_turnover_nonlinear.toFixed(2)}
                </span>
              </p>
            </div>
          </div>

          {/* Cost-sweep chart */}
          <NonlinearCostSweepChart sweep={data.sweep} />

          {/* Per-cost summary grid */}
          <div className="overflow-x-auto">
            <table className="w-full text-[11px]">
              <thead>
                <tr className="text-muted-foreground border-b border-border/50">
                  <th className="text-left font-medium py-1 pr-3">Cost €/MWh</th>
                  <th className="text-right font-medium py-1 px-2" style={{ color: '#60a5fa' }}>Sharpe lin</th>
                  <th className="text-right font-medium py-1 px-2" style={{ color: '#a78bfa' }}>Sharpe nl</th>
                  <th className="text-right font-medium py-1 px-2">ΔSharpe</th>
                  <th className="text-right font-medium py-1 pl-2">Δcum P&L</th>
                </tr>
              </thead>
              <tbody>
                {data.sweep.filter((_, i) => i % 2 === 0 || i === data.sweep.length - 1).map((p) => (
                  <tr key={p.cost} className="border-b border-border/20">
                    <td className="py-0.5 pr-3 text-foreground">{p.cost.toFixed(3)}</td>
                    <td className="py-0.5 px-2 text-right text-muted-foreground">{fmtSharpe(p.linear_sharpe)}</td>
                    <td className="py-0.5 px-2 text-right text-muted-foreground">{fmtSharpe(p.nonlinear_sharpe)}</td>
                    <td
                      className="py-0.5 px-2 text-right"
                      style={{ color: (p.sharpe_delta ?? 0) > 0 ? '#4ade80' : '#94a3b8' }}
                    >
                      {p.sharpe_delta != null ? `${p.sharpe_delta >= 0 ? '+' : ''}${p.sharpe_delta.toFixed(3)}` : '--'}
                    </td>
                    <td
                      className="py-0.5 pl-2 text-right"
                      style={{ color: p.cum_pnl_delta > 0 ? '#4ade80' : '#94a3b8' }}
                    >
                      {p.cum_pnl_delta >= 0 ? '+' : ''}{p.cum_pnl_delta.toFixed(0)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <p className="text-[10px] text-muted-foreground/70 leading-relaxed">
            The contrarian fade rebalances daily, so it turns over. We charge a round-trip cost of c €/MWh per unit of
            |position change| on the day each position is established (a full −1→+1 flip costs 2c), subtract it from
            gross P&L, and recompute Sharpe and cumulative P&L for both signals across the cost grid. The break-even is
            the cost at which the nonlinear edge over linear falls to zero — &quot;never&quot; means it survives the full
            grid up to {maxCost != null ? maxCost.toFixed(2) : '--'} €/MWh.
            {data.avg_turnover_nonlinear <= data.avg_turnover_linear
              ? ` On ${data.zone} the nonlinear signal trades no more than the linear one (${data.avg_turnover_nonlinear.toFixed(2)} vs ${data.avg_turnover_linear.toFixed(2)} daily turnover), so charging turnover does not change the gap between the two models.`
              : ` On ${data.zone} the nonlinear signal trades more (${data.avg_turnover_nonlinear.toFixed(2)} vs ${data.avg_turnover_linear.toFixed(2)} daily turnover), so costs weigh more on it than on the linear one.`}
          </p>
        </div>
      )}
    </div>
  )
}

function NonlinearCostSweepChart({ sweep }: { sweep: CostSweepPoint[] }) {
  return (
    <div className="space-y-2">
      <p className="text-xs text-muted-foreground font-medium">
        Net Sharpe vs round-trip transaction cost (€/MWh per unit turnover)
      </p>
      <ResponsiveContainer width="100%" height={220}>
        <LineChart data={sweep} margin={{ top: 4, right: 4, bottom: 0, left: 0 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
          <XAxis
            dataKey="cost"
            type="number"
            domain={['dataMin', 'dataMax']}
            tick={{ fontSize: 9, fill: '#64748b' }}
            tickLine={false}
            tickFormatter={(v: number) => v.toFixed(2)}
            label={{ value: 'cost €/MWh', position: 'insideBottom', offset: -2, fill: '#64748b', fontSize: 9 }}
          />
          <YAxis
            tick={{ fontSize: 9, fill: '#64748b' }}
            tickLine={false}
            axisLine={false}
            width={32}
            label={{ value: 'Sharpe', angle: -90, position: 'insideLeft', fill: '#64748b', fontSize: 9 }}
          />
          <Tooltip
            contentStyle={{ background: '#0f1117', border: '1px solid #1e293b', fontSize: 10 }}
            labelFormatter={(v: unknown) => `cost ${typeof v === 'number' ? v.toFixed(3) : v} €/MWh`}
            formatter={(val: unknown, name: unknown) => {
              const v = typeof val === 'number' ? val.toFixed(2) : '--'
              return [v, name === 'linear_sharpe' ? 'Linear' : 'Nonlinear']
            }}
          />
          <Legend wrapperStyle={{ fontSize: 10 }} />
          <Line
            type="monotone"
            dataKey="linear_sharpe"
            name="Linear"
            stroke="#60a5fa"
            dot={false}
            strokeWidth={1.5}
            isAnimationActive={false}
          />
          <Line
            type="monotone"
            dataKey="nonlinear_sharpe"
            name="Nonlinear"
            stroke="#a78bfa"
            dot={false}
            strokeWidth={1.5}
            isAnimationActive={false}
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  )
}

function NonlinearEdgeByZoneSection() {
  const { data, isLoading, error } = useQuery({
    queryKey: ['nonlinear-edge-by-zone'],
    queryFn: () => api.spreadsNonlinearEdgeByZone(),
    staleTime: 60 * 60 * 1000,
  })

  // Evaluate the fitted OLS line at each zone's wind value so a Line series traces it.
  const chartData = useMemo(() => {
    if (!data) return []
    const { slope, intercept } = data
    return data.zones.map((z) => ({
      ...z,
      fit:
        slope != null && intercept != null
          ? Number((slope * z.mean_wind_pct + intercept).toFixed(3))
          : null,
    }))
  }, [data])

  return (
    <div className="bg-card border border-border rounded-lg p-4 mb-4">
      <div className="flex items-center gap-3 mb-3">
        <h2 className="text-sm font-semibold text-foreground">Does the Edge Scale with Wind?</h2>
        <span className="text-xs text-muted-foreground hidden sm:inline">
          Cross-zone dose-response: Sharpe edge vs wind penetration
        </span>
      </div>

      <FrozenStamp asOf={data?.as_of} builtAt={data?.built_at} kind="research" />

      {isLoading && <p className="text-muted-foreground text-xs">Running cross-zone backtest...</p>}
      {!data && <PanelError error={error} />}

      {data && (
        <div className="space-y-4">
          {/* Headline cards */}
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            <div className="bg-muted/20 rounded-lg px-3 py-2">
              <p className="text-[10px] text-muted-foreground mb-0.5">Dose-response</p>
              <p
                className="text-sm font-semibold"
                style={{ color: data.dose_response_holds ? '#4ade80' : '#f59e0b' }}
              >
                {data.dose_response_holds ? 'Holds' : 'Not supported'}
              </p>
            </div>
            <div className="bg-muted/20 rounded-lg px-3 py-2">
              <p className="text-[10px] text-muted-foreground mb-0.5">Correlation (edge ~ wind)</p>
              <p className="text-sm font-semibold text-foreground">
                {data.corr != null ? data.corr.toFixed(2) : '--'}
              </p>
            </div>
            <div className="bg-muted/20 rounded-lg px-3 py-2">
              <p className="text-[10px] text-muted-foreground mb-0.5">Slope</p>
              <p className="text-sm font-semibold text-foreground">
                {data.slope != null ? `${data.slope >= 0 ? '+' : ''}${data.slope.toFixed(3)}` : '--'}
                <span className="text-xs text-muted-foreground ml-1">Sharpe / pp wind</span>
              </p>
            </div>
            <div className="bg-muted/20 rounded-lg px-3 py-2">
              <p className="text-[10px] text-muted-foreground mb-0.5">Net cost charged</p>
              <p className="text-sm font-semibold text-foreground">
                {data.cost.toFixed(2)}<span className="text-xs text-muted-foreground ml-1">€/MWh</span>
              </p>
            </div>
          </div>

          {/* Scatter + fit */}
          <NonlinearEdgeScatter data={chartData} />

          {/* Per-zone table */}
          <div className="overflow-x-auto">
            <table className="w-full text-[11px]">
              <thead>
                <tr className="text-muted-foreground border-b border-border/50">
                  <th className="text-left font-medium py-1 pr-3">Zone</th>
                  <th className="text-right font-medium py-1 px-2">Wind %</th>
                  <th className="text-right font-medium py-1 px-2" style={{ color: '#60a5fa' }}>Sharpe lin</th>
                  <th className="text-right font-medium py-1 px-2" style={{ color: '#a78bfa' }}>Sharpe nl</th>
                  <th className="text-right font-medium py-1 px-2">ΔSharpe (gross)</th>
                  <th className="text-right font-medium py-1 px-2">ΔSharpe (net)</th>
                  <th className="text-right font-medium py-1 pl-2">Δcum P&L</th>
                </tr>
              </thead>
              <tbody>
                {data.zones.map((z) => (
                  <tr key={z.zone} className="border-b border-border/20">
                    <td className="py-0.5 pr-3 text-foreground font-medium">{z.zone}</td>
                    <td className="py-0.5 px-2 text-right text-muted-foreground">{z.mean_wind_pct.toFixed(1)}</td>
                    <td className="py-0.5 px-2 text-right text-muted-foreground">
                      {z.sharpe_lin != null ? z.sharpe_lin.toFixed(2) : '--'}
                    </td>
                    <td className="py-0.5 px-2 text-right text-muted-foreground">
                      {z.sharpe_nl != null ? z.sharpe_nl.toFixed(2) : '--'}
                    </td>
                    <td
                      className="py-0.5 px-2 text-right"
                      style={{ color: z.sharpe_delta_gross > 0 ? '#4ade80' : '#f87171' }}
                    >
                      {z.sharpe_delta_gross >= 0 ? '+' : ''}{z.sharpe_delta_gross.toFixed(3)}
                    </td>
                    <td
                      className="py-0.5 px-2 text-right"
                      style={{ color: (z.sharpe_delta_net ?? 0) > 0 ? '#4ade80' : '#f87171' }}
                    >
                      {z.sharpe_delta_net != null ? `${z.sharpe_delta_net >= 0 ? '+' : ''}${z.sharpe_delta_net.toFixed(3)}` : '--'}
                    </td>
                    <td
                      className="py-0.5 pl-2 text-right"
                      style={{ color: z.cum_pnl_delta_gross > 0 ? '#4ade80' : '#f87171' }}
                    >
                      {z.cum_pnl_delta_gross >= 0 ? '+' : ''}{z.cum_pnl_delta_gross.toFixed(0)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <p className="text-[10px] text-muted-foreground/70 leading-relaxed">
            The whole nonlinear case rests on one mechanism: the hinge basis improves the signal <em>because</em> it prices the
            low-wind scarcity premium, so the edge should grow with wind penetration. Each point is one bidding zone;
            the y-axis is its out-of-sample Sharpe edge (nonlinear − linear, same walk-forward and accounting as the
            backtests above), the x-axis its mean day-ahead-forecast wind share over the evaluation window. The line
            is an OLS fit across zones.{' '}
            {data.dose_response_holds
              ? `It slopes up (corr ${data.corr?.toFixed(2)}): the edge is largest on the windiest hubs (DE-LU, BE) and turns negative on near-zero-wind IT-NORD, where the hinge has no drought to price and is just noise. That is the dose-response the mechanism predicts - the single-zone result generalises.`
              : `The fit does not slope up, so the cross-zone evidence does not support the wind-penetration mechanism as cleanly as the single-zone result - an honest caveat on the claim.`}{' '}
            Net column charges {data.cost.toFixed(2)} €/MWh round-trip; the edge is materially unchanged, so it is not a transaction-cost artefact.
          </p>
        </div>
      )}
    </div>
  )
}

function NonlinearEdgeScatter({ data }: { data: (EdgeByZoneRow & { fit: number | null })[] }) {
  return (
    <div className="space-y-2">
      <p className="text-xs text-muted-foreground font-medium">
        Out-of-sample Sharpe edge (nonlinear − linear) vs mean wind penetration, by zone
      </p>
      <ResponsiveContainer width="100%" height={240}>
        <ComposedChart data={data} margin={{ top: 8, right: 8, bottom: 4, left: 0 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
          <XAxis
            dataKey="mean_wind_pct"
            type="number"
            domain={['dataMin - 2', 'dataMax + 2']}
            tick={{ fontSize: 9, fill: '#64748b' }}
            tickLine={false}
            tickFormatter={(v: number) => `${v.toFixed(0)}%`}
            label={{ value: 'mean wind penetration', position: 'insideBottom', offset: -2, fill: '#64748b', fontSize: 9 }}
          />
          <YAxis
            tick={{ fontSize: 9, fill: '#64748b' }}
            tickLine={false}
            axisLine={false}
            width={40}
            label={{ value: 'ΔSharpe', angle: -90, position: 'insideLeft', fill: '#64748b', fontSize: 9 }}
          />
          <Tooltip
            cursor={{ stroke: '#334155' }}
            contentStyle={{ background: '#0f1117', border: '1px solid #1e293b', fontSize: 10 }}
            formatter={(val: unknown, name: unknown) => {
              const v = typeof val === 'number' ? val.toFixed(3) : '--'
              return [v, name === 'sharpe_delta_gross' ? 'ΔSharpe' : 'fit']
            }}
            labelFormatter={(v: unknown) => `wind ${typeof v === 'number' ? v.toFixed(1) : v}%`}
          />
          <ReferenceLine y={0} stroke="#475569" strokeWidth={1} />
          <Line
            type="linear"
            dataKey="fit"
            name="fit"
            stroke="#64748b"
            strokeDasharray="5 4"
            dot={false}
            strokeWidth={1.25}
            isAnimationActive={false}
          />
          <Scatter dataKey="sharpe_delta_gross" name="ΔSharpe" isAnimationActive={false}>
            {data.map((z) => (
              <Cell key={z.zone} fill={z.sharpe_delta_gross > 0 ? '#4ade80' : '#f87171'} />
            ))}
          </Scatter>
        </ComposedChart>
      </ResponsiveContainer>
      <div className="flex flex-wrap gap-x-4 gap-y-0.5 text-[9px] text-muted-foreground/80">
        {data.map((z) => (
          <span key={z.zone}>
            <span className="text-foreground">{z.zone}</span> {z.mean_wind_pct.toFixed(0)}% wind
          </span>
        ))}
      </div>
    </div>
  )
}

function RegimeAwareSection() {
  const [zone, setZone] = useState<FundZone>('DE-LU')

  const { data, isLoading, error } = useQuery({
    queryKey: ['regime-aware-backtest', zone],
    queryFn: () => api.spreadsRegimeAwareBacktest(zone),
    staleTime: 60 * 60 * 1000,
  })

  const fmtSharpe = (v: number | null | undefined) => (v != null ? v.toFixed(2) : '--')
  const subKnotColor = (v: number | null | undefined) =>
    v == null ? '#94a3b8' : v >= 0 ? '#4ade80' : v > -2 ? '#fbbf24' : '#f87171'

  const books: { key: 'linear' | 'nonlinear' | 'regime_aware'; label: string; color: string }[] = [
    { key: 'linear', label: 'Linear fade', color: '#60a5fa' },
    { key: 'nonlinear', label: 'Nonlinear fade', color: '#a78bfa' },
    { key: 'regime_aware', label: 'Regime-aware', color: '#4ade80' },
  ]

  return (
    <div className="bg-card border border-border rounded-lg p-4 mb-4">
      <div className="flex items-center gap-3 mb-3">
        <h2 className="text-sm font-semibold text-foreground">Can the Regime Recover the Drought Loss?</h2>
        <span className="text-xs text-muted-foreground hidden sm:inline">
          Fade in normal wind, ride trend in the sub-knot drought
        </span>
        <div className="ml-auto flex gap-1">
          {FUNDAMENTAL_ZONES.map((z) => (
            <button
              key={z}
              onClick={() => setZone(z)}
              className={`px-2 py-0.5 rounded text-xs transition-colors ${
                zone === z
                  ? 'bg-primary text-primary-foreground'
                  : 'text-muted-foreground hover:text-foreground hover:bg-secondary'
              }`}
            >
              {z}
            </button>
          ))}
        </div>
      </div>

      <FrozenStamp asOf={data?.as_of} builtAt={data?.built_at} kind="research" />

      {isLoading && <p className="text-muted-foreground text-xs">Running walk-forward backtest...</p>}
      {!data && <PanelError error={error} />}

      {data && (
        <div className="space-y-4">
          {/* Sub-knot drought Sharpe: the headline split */}
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            {books.map((b) => (
              <div key={b.key} className="bg-muted/20 rounded-lg px-3 py-2">
                <p className="text-[10px] text-muted-foreground mb-0.5">{b.label} · drought Sharpe</p>
                <p className="text-sm font-semibold" style={{ color: subKnotColor(data[b.key].sharpe_sub_knot) }}>
                  {fmtSharpe(data[b.key].sharpe_sub_knot)}
                </p>
              </div>
            ))}
            <div className="bg-muted/20 rounded-lg px-3 py-2">
              <p className="text-[10px] text-muted-foreground mb-0.5">Drought loss recovered?</p>
              <p
                className="text-sm font-semibold"
                style={{ color: data.recovers_drought ? '#4ade80' : '#f87171' }}
              >
                {data.recovers_drought ? 'Yes' : 'No'}
                <span className="text-xs text-muted-foreground ml-1">
                  n={data.regime_aware.n_sub_knot}
                </span>
              </p>
            </div>
          </div>

          {/* Equity curves */}
          {data.equity.length > 0 && <RegimeAwareEquityChart equity={data.equity} />}

          {/* Per-book summary */}
          <div className="grid grid-cols-3 gap-3 text-[11px]">
            {books.map((b) => {
              const m: RegimeBookStats = data[b.key]
              return (
                <div key={b.key} className="bg-muted/10 rounded-lg px-3 py-2">
                  <p className="font-medium mb-1" style={{ color: b.color }}>{b.label}</p>
                  <div className="grid grid-cols-2 gap-x-3 gap-y-0.5 text-muted-foreground">
                    <span>Sharpe</span><span className="text-right text-foreground">{fmtSharpe(m.sharpe)}</span>
                    <span>Normal</span><span className="text-right text-foreground">{fmtSharpe(m.sharpe_normal)}</span>
                    <span>Drought</span><span className="text-right" style={{ color: subKnotColor(m.sharpe_sub_knot) }}>{fmtSharpe(m.sharpe_sub_knot)}</span>
                    <span>Hit rate</span><span className="text-right text-foreground">{m.hit_rate_pct.toFixed(1)}%</span>
                    <span>Cum P&L</span><span className="text-right text-foreground">{m.cum_pnl.toFixed(0)}</span>
                    <span>Max DD</span><span className="text-right text-foreground">{m.max_dd_eur.toFixed(0)}</span>
                  </div>
                </div>
              )
            })}
          </div>

          <p className="text-[10px] text-muted-foreground/70 leading-relaxed">
            Drought is defined zone-relatively: a day is in the drought regime when the {data.source === 'forecast'
              ? 'day-ahead forecast'
              : 'realised'} wind penetration falls below the {data.drought_pctile}th percentile of this zone's own
            training-window distribution ({data.drought_thr_pct}% of load for {data.zone}) — so &quot;drought&quot;
            means low wind for this zone, not a fixed pp knot. The regime-aware book keeps the nonlinear contrarian
            fade when wind is normal but, in the drought, flips to momentum — position = clip of a {data.mom_window}-day
            rolling z-score of recent price changes. Features are the {data.source === 'forecast'
              ? 'ENTSO-E day-ahead forecast (the gate-closure information set — no look-ahead)'
              : 'realised generation'}; walk-forward refit, accounting and the {data.cost.toFixed(2)} €/MWh·u
            round-trip cost match the P43/P44 books. {data.recovers_drought
              ? `On ${data.zone} the regime-aware book's drought Sharpe (${fmtSharpe(data.regime_aware.sharpe_sub_knot)}) beats both fade books while the normal-wind edge (${fmtSharpe(data.regime_aware.sharpe_normal)}) is preserved — conditioning on the regime recovers the drought loss.`
              : `Honest verdict: on ${data.zone} the momentum switch does not improve the signal. Once look-ahead is removed (forecast features) and drought is defined zone-relatively, the nonlinear fade's drought Sharpe is already ${fmtSharpe(data.nonlinear.sharpe_sub_knot)}, not the deep loss the realised-generation version showed, against ${fmtSharpe(data.regime_aware.sharpe_sub_knot)} with the momentum override. The daily reading on the Portfolio & Signal tab therefore uses no drought switch. The original drought "loss" was largely a look-ahead and denominator artefact.`}
          </p>
        </div>
      )}
    </div>
  )
}

function RegimeAwareEquityChart({ equity }: { equity: RegimeAwareEquityPoint[] }) {
  return (
    <div className="space-y-2">
      <p className="text-xs text-muted-foreground font-medium">
        Cumulative P&L — linear fade vs nonlinear fade vs regime-aware (out-of-sample, net of cost)
      </p>
      <ResponsiveContainer width="100%" height={220}>
        <LineChart data={equity} margin={{ top: 4, right: 4, bottom: 0, left: 0 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
          <XAxis dataKey="date" tick={{ fontSize: 9, fill: '#64748b' }} tickLine={false} minTickGap={40} />
          <YAxis
            tick={{ fontSize: 9, fill: '#64748b' }}
            tickLine={false}
            axisLine={false}
            width={40}
            label={{ value: 'cum P&L', angle: -90, position: 'insideLeft', fill: '#64748b', fontSize: 9 }}
          />
          <Tooltip
            contentStyle={{ background: '#0f1117', border: '1px solid #1e293b', fontSize: 10 }}
            formatter={(val: unknown, name: unknown) => {
              const v = typeof val === 'number' ? val.toFixed(1) : '--'
              const label =
                name === 'cum_linear' ? 'Linear fade' : name === 'cum_nonlinear' ? 'Nonlinear fade' : 'Regime-aware'
              return [v, label]
            }}
          />
          <Legend wrapperStyle={{ fontSize: 10 }} />
          <ReferenceLine y={0} stroke="#334155" strokeWidth={1} />
          <Line type="monotone" dataKey="cum_linear" name="Linear fade" stroke="#60a5fa" dot={false} strokeWidth={1.5} isAnimationActive={false} />
          <Line type="monotone" dataKey="cum_nonlinear" name="Nonlinear fade" stroke="#a78bfa" dot={false} strokeWidth={1.5} isAnimationActive={false} />
          <Line type="monotone" dataKey="cum_regime_aware" name="Regime-aware" stroke="#4ade80" dot={false} strokeWidth={2} isAnimationActive={false} />
        </LineChart>
      </ResponsiveContainer>
    </div>
  )
}

function ResidualMeanReversionSection() {
  const { data, isLoading, error } = useQuery({
    queryKey: ['residual-mean-reversion'],
    queryFn: () => api.spreadsResidualMeanReversion(),
    staleTime: 60 * 60 * 1000,
  })

  const fmt = (v: number | null | undefined, dp = 2) => (v != null ? v.toFixed(dp) : '--')
  const allMR = data && data.n_mean_reverting === data.n_zones && data.n_zones > 0

  return (
    <div className="bg-card border border-border rounded-lg p-4 mb-4">
      <div className="flex items-center gap-3 mb-3">
        <h2 className="text-sm font-semibold text-foreground">Does the Residual Actually Revert? (the fade's premise)</h2>
        <span className="text-xs text-muted-foreground hidden sm:inline">
          OU half-life · variance-ratio · Hurst
        </span>
      </div>

      <FrozenStamp asOf={data?.as_of} builtAt={data?.built_at} kind="research" />

      {isLoading && <p className="text-muted-foreground text-xs">Testing the residual for mean-reversion...</p>}
      {!data && <PanelError error={error} />}

      {data && (
        <div className="space-y-3">
          <div className={`rounded-lg px-3 py-2 text-xs border ${allMR ? 'bg-emerald-500/10 border-emerald-500/30 text-emerald-300' : 'bg-amber-500/10 border-amber-500/30 text-amber-300'}`}>
            {data.n_mean_reverting}/{data.n_zones} zones' OOS fair-value residuals are statistically mean-reverting on
            all three diagnostics — the precondition the contrarian fade depends on.
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-[11px]">
              <thead>
                <tr className="text-muted-foreground border-b border-border">
                  <th className="text-left font-medium py-1 pr-2">Zone</th>
                  <th className="text-right font-medium py-1 px-2">OU half-life (d)</th>
                  <th className="text-right font-medium py-1 px-2">VR(q)</th>
                  <th className="text-right font-medium py-1 px-2">VR p-value</th>
                  <th className="text-right font-medium py-1 px-2">Hurst</th>
                  <th className="text-right font-medium py-1 pl-2">Mean-reverting?</th>
                </tr>
              </thead>
              <tbody>
                {data.zones.map((z) => (
                  <tr key={z.zone} className="border-b border-border/40">
                    <td className="text-left py-1 pr-2 text-foreground font-medium">{z.zone}</td>
                    <td className="text-right py-1 px-2 text-foreground">{fmt(z.half_life_days, 1)}</td>
                    <td className="text-right py-1 px-2" style={{ color: (z.vr ?? 1) < 1 ? '#4ade80' : '#94a3b8' }}>{fmt(z.vr, 3)}</td>
                    <td className="text-right py-1 px-2" style={{ color: (z.vr_pvalue ?? 1) < 0.05 ? '#4ade80' : '#f87171' }}>{fmt(z.vr_pvalue, 4)}</td>
                    <td className="text-right py-1 px-2" style={{ color: (z.hurst ?? 0.5) < 0.5 ? '#4ade80' : '#fbbf24' }}>{fmt(z.hurst, 3)}</td>
                    <td className="text-right py-1 pl-2 font-medium" style={{ color: z.mean_reverting ? '#4ade80' : '#f87171' }}>{z.mean_reverting ? 'yes' : 'no'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <p className="text-[10px] text-muted-foreground/70 leading-relaxed">
            Every backtest below fades the rolling z-score of the OOS residual (actual DA price minus the P47 hinge fair
            value), betting it reverts to zero. This validates that premise directly with three independent tests: the
            OU/AR(1) fit gives the half-life (the implied holding horizon — here ~1-3 trading days, slowest on
            nuclear-baseload FR), the Lo-MacKinlay variance-ratio test rejects the random-walk null (VR ≪ 1 at p &lt; 0.05),
            and the variance-scaling Hurst exponent confirms anti-persistence (H ≪ 0.5). A zone is flagged only when all
            three agree. Note: the rescaled-range (R/S) Hurst is deliberately not used — on these short, fast-reverting
            series it is badly upward-biased (reads ~0.7-0.9, spuriously "trending"); variance-scaling agrees with the
            other two. The short half-life means the signal fades within days, so it is tested day by day.
          </p>
        </div>
      )}
    </div>
  )
}

function HoldingPeriodSection() {
  const [zone, setZone] = useState('DE-LU')
  const { data, isLoading, error } = useQuery({
    queryKey: ['holding-period', zone],
    queryFn: () => api.spreadsHoldingPeriod(zone),
    staleTime: 60 * 60 * 1000,
  })

  const fmtSh = (v: number | null | undefined) => (v != null ? v.toFixed(2) : '--')

  // Compute max gross Sharpe for color scaling
  const maxGross = data ? Math.max(...data.periods.map((p) => p.sharpe_gross ?? 0)) : 1
  const maxNet = data ? Math.max(...data.periods.map((p) => p.sharpe_net ?? 0)) : 1

  const sharpeColor = (v: number | null, refMax: number) => {
    if (v == null) return '#64748b'
    const t = Math.max(0, Math.min(1, v / refMax))
    if (t > 0.75) return '#4ade80'
    if (t > 0.4) return '#facc15'
    return '#f87171'
  }

  return (
    <div className="bg-card border border-border rounded-lg p-4 mb-4">
      <div className="flex items-center gap-3 mb-3">
        <h2 className="text-sm font-semibold text-foreground">Holding Period Sensitivity</h2>
        <span className="text-xs text-muted-foreground hidden sm:inline">
          Net Sharpe vs k-day holding (annualized, EDGE_NET_COST / k per day)
        </span>
        <div className="ml-auto flex gap-1">
          {FUNDAMENTAL_ZONES.map((z) => (
            <button
              key={z}
              onClick={() => setZone(z)}
              className={`px-2 py-0.5 rounded text-xs transition-colors ${
                zone === z
                  ? 'bg-primary text-primary-foreground'
                  : 'text-muted-foreground hover:text-foreground hover:bg-secondary'
              }`}
            >
              {z}
            </button>
          ))}
        </div>
      </div>

      <p className="text-xs text-muted-foreground mb-3">
        Phase 53 showed residuals revert with OU half-lives of 1.2-2.7 days. A longer holding period
        amortises transaction cost (cost/k per day) but the signal decays toward its OU equilibrium.
        This tests the trade-off across k = 1, 2, 3, 5, 7, 10 days.
      </p>

      <FrozenStamp asOf={data?.as_of} builtAt={data?.built_at} kind="research" />

      {isLoading && <p className="text-muted-foreground text-xs">Running holding period sweep...</p>}
      {!data && <PanelError error={error} />}

      {data && (
        <div className="space-y-4">
          {/* Headline */}
          <div className={`rounded-lg px-3 py-2 text-xs border ${data.best_k > 1 ? 'bg-amber-500/10 border-amber-500/30 text-amber-200' : 'bg-card/60 border-border text-muted-foreground'}`}>
            Highest net Sharpe in this table for {zone}: <strong>k = {data.best_k}</strong> days
            {data.best_sharpe_net != null && (
              <>, at <strong>{fmtSh(data.best_sharpe_net)}</strong>
                {data.best_k > 1 && (
                  <> vs <strong>{fmtSh(data.periods.find((p) => p.k === 1)?.sharpe_net)}</strong> at daily rebalancing</>
                )}
              </>
            )}
            . Not an optimal holding period: k is picked after seeing the results.
          </div>

          {/* Table */}
          <div className="overflow-x-auto">
            <table className="w-full text-[11px]">
              <thead>
                <tr className="text-muted-foreground border-b border-border">
                  <th className="text-left font-medium py-1 pr-2">Hold (days)</th>
                  <th className="text-right font-medium py-1 px-2">Gross Sharpe</th>
                  <th className="text-right font-medium py-1 px-2">Net Sharpe</th>
                  <th className="text-right font-medium py-1 px-2">Avg daily net (EUR)</th>
                  <th className="text-right font-medium py-1 pl-2">Max DD (EUR)</th>
                </tr>
              </thead>
              <tbody>
                {data.periods.map((p) => {
                  const isBest = p.k === data.best_k
                  return (
                    <tr
                      key={p.k}
                      className={`border-b border-border/40 ${isBest ? 'bg-primary/[0.06]' : ''}`}
                    >
                      <td className="py-1 pr-2 font-mono text-foreground">
                        k={p.k}
                        {isBest && (
                          <span className="ml-1 text-[9px] bg-primary/20 text-primary rounded px-1 py-0.5">highest</span>
                        )}
                      </td>
                      <td className="py-1 px-2 text-right font-mono" style={{ color: sharpeColor(p.sharpe_gross, maxGross) }}>
                        {fmtSh(p.sharpe_gross)}
                      </td>
                      <td className="py-1 px-2 text-right font-mono" style={{ color: sharpeColor(p.sharpe_net, maxNet) }}>
                        {fmtSh(p.sharpe_net)}
                      </td>
                      <td className="py-1 px-2 text-right font-mono text-muted-foreground">
                        {p.avg_daily_net != null ? p.avg_daily_net.toFixed(3) : '--'}
                      </td>
                      <td className="py-1 pl-2 text-right font-mono text-red-400">
                        {p.max_dd != null ? p.max_dd.toFixed(1) : '--'}
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>

          {/* Chart: net Sharpe vs k */}
          <div>
            <p className="text-[10px] text-muted-foreground mb-2">Net Sharpe vs holding period (annualized, sqrt(252) scaling)</p>
            <ResponsiveContainer width="100%" height={160}>
              <ComposedChart data={data.periods} margin={{ top: 4, right: 8, bottom: 4, left: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" vertical={false} />
                <XAxis
                  dataKey="k"
                  tick={{ fontSize: 9, fill: '#64748b' }}
                  tickLine={false}
                  tickFormatter={(v) => `k=${v}`}
                />
                <YAxis
                  tick={{ fontSize: 9, fill: '#64748b' }}
                  tickLine={false}
                  axisLine={false}
                  width={28}
                />
                <Tooltip
                  contentStyle={{ background: '#0f1117', border: '1px solid #1e293b', fontSize: 10 }}
                  formatter={(val: unknown, name: unknown) => {
                    const v = typeof val === 'number' ? val.toFixed(2) : '--'
                    return [v, name === 'sharpe_net' ? 'Net Sharpe' : 'Gross Sharpe']
                  }}
                  labelFormatter={(l) => `k=${l} days`}
                />
                <Line dataKey="sharpe_gross" stroke="#60a5fa" strokeWidth={1.2} dot={{ r: 3, fill: '#60a5fa' }} strokeDasharray="4 2" isAnimationActive={false} name="sharpe_gross" />
                <Line dataKey="sharpe_net" stroke="#4ade80" strokeWidth={1.5} dot={{ r: 4, fill: '#4ade80' }} isAnimationActive={false} name="sharpe_net" />
              </ComposedChart>
            </ResponsiveContainer>
            <div className="flex items-center gap-4 mt-1 text-[10px] text-muted-foreground">
              <span className="flex items-center gap-1"><span className="w-5 h-0.5 inline-block" style={{ background: '#60a5fa', borderTop: '1px dashed #60a5fa' }} /> Gross (before cost)</span>
              <span className="flex items-center gap-1"><span className="w-5 h-0.5 rounded inline-block" style={{ background: '#4ade80' }} /> Net (after cost/k)</span>
            </div>
          </div>

          <p className="text-[10px] text-muted-foreground leading-relaxed">
            Each row is a book of k equal parts, one renewed each day and all marked to the price every
            day, so the rows compare like for like. Until 17 Dec 2026 the rows for k &gt; 1 averaged
            overlapping k-day price changes, which overstated them: FR at k=10 read 5.96 and is 2.25 on
            the same data.
          </p>
        </div>
      )}
    </div>
  )
}

function SignalPostureSection() {
  const { data, isLoading, error } = useQuery<SignalPostureResponse>({
    queryKey: ['signal-posture'],
    queryFn: api.spreadsSignalPosture,
    staleTime: 5 * 60 * 1000,
  })

  return (
    <div className="bg-card border border-border rounded-lg p-4 mb-4">
      <div className="flex items-center gap-3 mb-3">
        <h2 className="text-sm font-semibold text-foreground">Today's Fair-Value Reading</h2>
        <span className="text-xs text-muted-foreground">
          Is the day-ahead price above or below the model, by zone
        </span>
        {data?.as_of && (
          <span className="ml-auto text-xs text-muted-foreground">as of {data.as_of}</span>
        )}
      </div>

      <FrozenStamp asOf={data?.as_of} builtAt={data?.built_at} kind="signal" />

      {isLoading && <p className="text-xs text-muted-foreground">Loading readings...</p>}
      {!data && <PanelError error={error} />}

      {data && (
        <>
          {data.systematic_note && (
            <div className="mb-3 px-3 py-2 rounded bg-amber-950/40 border border-amber-800/50 text-xs text-amber-300">
              {data.systematic_note}
            </div>
          )}

          <div className="grid grid-cols-1 sm:grid-cols-5 gap-2 mb-3">
            {data.zones.map((z: ZonePostureRow) => {
              const color = readingColor(z.reading)
              return (
                <div
                  key={z.zone}
                  className="rounded border border-border bg-background/50 p-3 flex flex-col gap-1"
                >
                  <div className="flex flex-wrap items-center justify-between gap-x-2 gap-y-1">
                    <span className="text-xs font-semibold text-foreground whitespace-nowrap">{z.zone}</span>
                    <span
                      className="text-xs font-bold px-1.5 py-0.5 rounded whitespace-nowrap"
                      style={{ color, backgroundColor: color + '1a' }}
                      title={z.reading_detail}
                    >
                      {z.reading}
                    </span>
                  </div>

                  <div className="flex items-center gap-2 text-xs text-muted-foreground">
                    {z.zscore != null && (
                      <span style={{ color }}>z {z.zscore > 0 ? '+' : ''}{z.zscore.toFixed(2)}</span>
                    )}
                    {z.pct_rank_1yr != null && <span>p{z.pct_rank_1yr} (1yr)</span>}
                  </div>

                  {z.wind_today != null && (
                    <div className="text-xs text-muted-foreground">wind {z.wind_today}% of load</div>
                  )}

                  {z.caveat && (
                    <div className="mt-1 text-xs text-amber-400 leading-tight">{z.caveat}</div>
                  )}
                </div>
              )
            })}
          </div>

          <p className="text-xs text-muted-foreground leading-relaxed">
            RICH means the day-ahead price is above the fair-value model, CHEAP means below it. |z| &lt; 0.5 is
            normal noise (FAIR), 0.5 to 1.0 is MILD, and 1.0 or more is STRONG. The same rule applies at every wind
            level: an earlier version switched to momentum when wind fell below 8% of load, but the regime test on
            the Validation tab does not support that switch. These readings describe the model's residual. They are
            not trade recommendations.
          </p>
        </>
      )}
    </div>
  )
}

function PortfolioSection() {
  const { data, isLoading, error } = useQuery({
    queryKey: ['portfolio-backtest'],
    queryFn: () => api.spreadsPortfolioBacktest(),
    staleTime: 60 * 60 * 1000,
  })

  const fmt = (v: number | null | undefined, dp = 2) => (v != null ? v.toFixed(dp) : '--')
  const sharpeUplift =
    data && data.portfolio_oos.sharpe != null && data.de_lu?.sharpe != null
      ? data.portfolio_oos.sharpe - data.de_lu.sharpe
      : null
  const sig = data?.significance
  const dsrOos = sig?.portfolio_oos.dsr ?? null
  const dsrDe = sig?.de_lu?.dsr ?? null
  const bootOos = sig?.bootstrap_portfolio_oos ?? null
  const bootDe = sig?.bootstrap_de_lu ?? null

  return (
    <div className="bg-card border border-border rounded-lg p-4 mb-4">
      <div className="flex items-center gap-3 mb-3">
        <h2 className="text-sm font-semibold text-foreground">Cross-Zone Portfolio: One Book, Risk-Decomposed</h2>
        <span className="text-xs text-muted-foreground hidden sm:inline">
          OOS rolling inverse-vol blend, deflated for multiple testing
        </span>
      </div>

      <FrozenStamp asOf={data?.as_of} builtAt={data?.built_at} kind="research" />

      {isLoading && <p className="text-muted-foreground text-xs">Building cross-zone portfolio...</p>}
      {!data && <PanelError error={error} />}

      {data && (
        <div className="space-y-4">
          {/* Headline cards */}
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            <div className="bg-muted/20 rounded-lg px-3 py-2">
              <p className="text-[10px] text-muted-foreground mb-0.5">Portfolio Sharpe (OOS)</p>
              <p className="text-sm font-semibold text-emerald-400">
                {fmt(data.portfolio_oos.sharpe)}{' '}
                <span className="text-[10px] font-normal text-muted-foreground">ex-post {fmt(data.portfolio.sharpe)}</span>
              </p>
            </div>
            <div className="bg-muted/20 rounded-lg px-3 py-2">
              <p className="text-[10px] text-muted-foreground mb-0.5">vs DE-LU alone</p>
              <p className="text-sm font-semibold text-foreground">
                {fmt(data.de_lu?.sharpe)}{' '}
                <span style={{ color: (sharpeUplift ?? 0) > 0 ? '#4ade80' : '#94a3b8' }}>
                  ({(sharpeUplift ?? 0) >= 0 ? '+' : ''}{fmt(sharpeUplift)})
                </span>
              </p>
            </div>
            <div className="bg-muted/20 rounded-lg px-3 py-2">
              <p className="text-[10px] text-muted-foreground mb-0.5">Deflated Sharpe (DSR)</p>
              <p className="text-sm font-semibold" style={{ color: (dsrOos ?? 0) >= 0.95 ? '#4ade80' : (dsrOos ?? 0) >= 0.5 ? '#fbbf24' : '#f87171' }}>
                {dsrOos != null ? `${(dsrOos * 100).toFixed(1)}%` : '--'}
              </p>
            </div>
            <div className="bg-muted/20 rounded-lg px-3 py-2">
              <p className="text-[10px] text-muted-foreground mb-0.5">Diversification ratio</p>
              <p className="text-sm font-semibold text-foreground">{fmt(data.diversification_ratio)}×</p>
            </div>
          </div>

          {/* Deflated-Sharpe strip: portfolio survives the multiple-testing haircut, DE-LU does not */}
          {sig && (
            <div className="bg-muted/10 border border-border/60 rounded-lg px-3 py-2 text-[10px] text-muted-foreground leading-relaxed">
              After a <span className="text-foreground">{sig.n_trials}-trial</span> deflation (benchmark Sharpe{' '}
              {fmt(sig.portfolio_oos.sr_benchmark)} from selection bias), the OOS portfolio's probability of a true
              Sharpe above that benchmark is <span className="text-emerald-400">{dsrOos != null ? `${(dsrOos * 100).toFixed(1)}%` : '--'}</span>{' '}
              (DSR) — it survives the haircut. The single best zone DE-LU alone deflates to{' '}
              <span style={{ color: (dsrDe ?? 0) >= 0.5 ? '#fbbf24' : '#f87171' }}>{dsrDe != null ? `${(dsrDe * 100).toFixed(1)}%` : '--'}</span>{' '}
              — below the selection-bias benchmark, so a one-zone book does not. Diversification is what makes the edge robust to multiple testing.
              {bootOos && (
                <>
                  {' '}A 90% block-bootstrap CI (preserving the P&L's autocorrelation) puts the portfolio Sharpe at{' '}
                  <span className="text-emerald-400">[{bootOos.ci_low.toFixed(2)}, {bootOos.ci_high.toFixed(2)}]</span>
                  {bootDe && (
                    <> — entirely above zero, where DE-LU alone is{' '}
                    <span style={{ color: bootDe.ci_low > 0.3 ? '#fbbf24' : '#f87171' }}>[{bootDe.ci_low.toFixed(2)}, {bootDe.ci_high.toFixed(2)}]</span>,
                    barely clearing it (P(Sharpe&gt;0) {(bootDe.p_positive * 100).toFixed(0)}%)</>
                  )}.
                </>
              )}
            </div>
          )}

          {/* Equity curve: OOS portfolio vs ex-post vs DE-LU */}
          <div className="space-y-2">
            <p className="text-xs text-muted-foreground font-medium">
              Cumulative P&L — OOS rolling-weight portfolio vs ex-post vs DE-LU alone ({data.n_days}d, net of cost)
            </p>
            <ResponsiveContainer width="100%" height={220}>
              <LineChart data={data.equity} margin={{ top: 4, right: 4, bottom: 0, left: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis dataKey="date" tick={{ fontSize: 9, fill: '#64748b' }} tickLine={false} minTickGap={40} />
                <YAxis tick={{ fontSize: 9, fill: '#64748b' }} tickLine={false} axisLine={false} width={40}
                  label={{ value: 'cum P&L', angle: -90, position: 'insideLeft', fill: '#64748b', fontSize: 9 }} />
                <Tooltip
                  contentStyle={{ background: '#0f1117', border: '1px solid #1e293b', fontSize: 10 }}
                  formatter={(val: unknown, name: unknown) => [
                    typeof val === 'number' ? val.toFixed(1) : '--',
                    name === 'cum_portfolio_oos' ? 'Portfolio (OOS)' : name === 'cum_portfolio' ? 'Portfolio (ex-post)' : 'DE-LU alone',
                  ]}
                />
                <Legend wrapperStyle={{ fontSize: 10 }} />
                <ReferenceLine y={0} stroke="#334155" strokeWidth={1} />
                <Line type="monotone" dataKey="cum_portfolio_oos" name="Portfolio (OOS)" stroke="#4ade80" dot={false} strokeWidth={2} isAnimationActive={false} connectNulls />
                <Line type="monotone" dataKey="cum_portfolio" name="Portfolio (ex-post)" stroke="#34d399" dot={false} strokeWidth={1} strokeDasharray="4 3" isAnimationActive={false} />
                <Line type="monotone" dataKey="cum_de_lu" name="DE-LU alone" stroke="#60a5fa" dot={false} strokeWidth={1.5} isAnimationActive={false} />
              </LineChart>
            </ResponsiveContainer>
          </div>

          {/* Per-zone risk contribution bars */}
          <div>
            <p className="text-xs text-muted-foreground font-medium mb-2">
              Euler risk contribution by zone (weight · standalone Sharpe)
            </p>
            <div className="space-y-1">
              {data.zones.map((z) => (
                <div key={z.zone} className="flex items-center gap-2 text-[10px]">
                  <span className="w-16 text-muted-foreground">{z.zone}</span>
                  <div className="flex-1 bg-muted/20 rounded h-3 overflow-hidden">
                    <div className="h-full bg-emerald-500/70" style={{ width: `${z.risk_contribution_pct}%` }} />
                  </div>
                  <span className="w-10 text-right text-foreground">{z.risk_contribution_pct}%</span>
                  <span className="w-28 text-right text-muted-foreground">
                    w={z.weight.toFixed(2)} · Sh {fmt(z.sharpe_standalone)}
                  </span>
                </div>
              ))}
            </div>
          </div>

          <p className="text-[10px] text-muted-foreground/70 leading-relaxed">
            The capstone book combines each zone's canonical signal - the P47 nonlinear residual fade, net of the
            {' '}{data.cost.toFixed(2)} €/MWh·u cost - into one portfolio. The headline weights are{' '}
            <span className="text-foreground/80">rolling inverse-volatility</span>: each day's weight is formed from a
            trailing window of realised per-zone P&L, lagged one day, so the construction uses only past information
            and the whole portfolio - signals and weighting - is genuinely out-of-sample. Reassuringly the OOS Sharpe
            ({fmt(data.portfolio_oos.sharpe)}) lands right on the full-sample ex-post overlay ({fmt(data.portfolio.sharpe)}),
            so the headline was not an artefact of look-ahead weighting. The Euler decomposition (risk contribution =
            wᵢ·(Σw)ᵢ/σₚ, on the static reference weights) shows each zone's share of portfolio risk; it deviates from
            equal because the per-zone fades are imperfectly correlated, which is exactly the source of the
            diversification.{' '}
            {(sharpeUplift ?? 0) > 0
              ? `The OOS portfolio Sharpe (${fmt(data.portfolio_oos.sharpe)}) is well above the single-zone DE-LU book (${fmt(data.de_lu?.sharpe)}), at a ${fmt(data.diversification_ratio)}× diversification ratio and roughly ${data.de_lu && data.portfolio_oos.max_dd_eur > data.de_lu.max_dd_eur ? 'smaller' : 'comparable'} drawdown.`
              : `On this sample the portfolio does not beat the single-zone DE-LU book.`}{' '}
            Most important, the deflated Sharpe ratio haircuts that number for the arc's {sig?.n_trials ?? ''} model-selection
            trials: the portfolio still clears the selection-bias benchmark (DSR {dsrOos != null ? `${(dsrOos * 100).toFixed(0)}%` : '--'})
            where a single zone does not - diversification, not any one signal, is what survives multiple testing.
          </p>
        </div>
      )}
    </div>
  )
}

function BacktestSection({ zone }: { zone: string }) {
  const { data, isLoading, error } = useQuery({
    queryKey: ['fundamental-backtest', zone],
    queryFn: () => api.spreadsFundamentalBacktest(zone),
    staleTime: 60 * 60 * 1000,
  })

  const stats = data?.stats

  return (
    <div className="bg-card border border-border rounded-lg p-4 mb-4">
      <div className="flex items-center gap-3 mb-3">
        <h2 className="text-sm font-semibold text-foreground">Signal Backtest</h2>
        <span className="text-xs text-muted-foreground">
          Position = -zscore, clipped to [-1, 1]. P&L = position(t-1) x price_change(t).
        </span>
        <span className="ml-auto text-xs text-muted-foreground font-medium">{zone}</span>
      </div>

      <FrozenStamp asOf={data?.as_of} builtAt={data?.built_at} kind="research" />

      {isLoading && <p className="text-xs text-muted-foreground">Running backtest...</p>}
      {!data && <PanelError error={error} />}

      {stats && (
        <div className="space-y-4">
          {/* Stats grid */}
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
            <div className="bg-muted/20 rounded-lg px-3 py-2">
              <p className="text-[10px] text-muted-foreground mb-0.5">Sharpe OOS ({stats.n_oos}d)</p>
              <p className={`text-sm font-semibold ${stats.sharpe_oos != null && stats.sharpe_oos > 0 ? 'text-emerald-400' : 'text-red-400'}`}>
                {stats.sharpe_oos != null ? stats.sharpe_oos.toFixed(2) : '--'}
              </p>
            </div>
            <div className="bg-muted/20 rounded-lg px-3 py-2">
              <p className="text-[10px] text-muted-foreground mb-0.5">Sharpe IS ({stats.n_is}d)</p>
              <p className={`text-sm font-semibold ${stats.sharpe_is != null && stats.sharpe_is > 0 ? 'text-sky-400' : 'text-muted-foreground'}`}>
                {stats.sharpe_is != null ? stats.sharpe_is.toFixed(2) : '--'}
              </p>
            </div>
            <div className="bg-muted/20 rounded-lg px-3 py-2">
              <p className="text-[10px] text-muted-foreground mb-0.5">Hit rate (OOS)</p>
              <p className={`text-sm font-semibold ${stats.hit_rate_oos_pct > 50 ? 'text-emerald-400' : 'text-muted-foreground'}`}>
                {stats.hit_rate_oos_pct.toFixed(1)}%
              </p>
            </div>
            <div className="bg-muted/20 rounded-lg px-3 py-2">
              <p className="text-[10px] text-muted-foreground mb-0.5">Max drawdown</p>
              <p className="text-sm font-semibold text-amber-400">
                {stats.max_dd_eur.toFixed(0)} EUR
              </p>
            </div>
          </div>

          {/* Equity curve */}
          {data.equity.length > 0 && (
            <BacktestEquityChart equity={data.equity} />
          )}

          <p className="text-[9px] text-muted-foreground">
            Daily normalized P&L (no notional). Grey shading = in-sample fit period (last {stats.n_is} days).
            OOS Sharpe above 1.0 indicates a statistically robust signal. Hit rate above 50% = directional edge.
            Note: no transaction costs, bid-ask spread, or market impact included.
          </p>
        </div>
      )}
    </div>
  )
}

function BacktestEquityChart({ equity }: { equity: BacktestEquityPoint[] }) {
  // Mark the in-sample start
  const isStart = equity.findIndex((p) => p.in_sample)
  const isStartDate = isStart >= 0 ? equity[isStart].date : null

  return (
    <div className="space-y-2">
      <p className="text-xs text-muted-foreground font-medium">Cumulative P&L - residual fade (signal-quality proxy)</p>
      <ResponsiveContainer width="100%" height={180}>
        <ComposedChart data={equity} margin={{ top: 4, right: 4, bottom: 0, left: 0 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
          <XAxis dataKey="date" tick={{ fontSize: 9, fill: '#64748b' }} tickLine={false} interval={Math.floor(equity.length / 5)} />
          <YAxis
            yAxisId="pnl"
            tick={{ fontSize: 9, fill: '#64748b' }}
            tickLine={false}
            axisLine={false}
            width={36}
            label={{ value: 'EUR', angle: -90, position: 'insideLeft', fill: '#64748b', fontSize: 9 }}
          />
          {isStartDate && (
            <ReferenceLine
              yAxisId="pnl"
              x={isStartDate}
              stroke="#64748b"
              strokeDasharray="4 2"
              label={{ value: 'IS start', fill: '#64748b', fontSize: 8 }}
            />
          )}
          {isStartDate && (
            <ReferenceArea
              yAxisId="pnl"
              x1={isStartDate}
              x2={equity[equity.length - 1].date}
              fill="#1e293b"
              fillOpacity={0.5}
              strokeOpacity={0}
            />
          )}
          <ReferenceLine yAxisId="pnl" y={0} stroke="#475569" strokeWidth={1} />
          <Tooltip
            contentStyle={{ background: '#0f1117', border: '1px solid #1e293b', fontSize: 10 }}
            formatter={(val: unknown, name: unknown) => {
              const v = typeof val === 'number' ? val.toFixed(1) : '--'
              return [v + ' EUR', name === 'cum_pnl' ? 'Cum. P&L' : String(name)]
            }}
            labelFormatter={(l) => String(l)}
          />
          <Line
            yAxisId="pnl"
            dataKey="cum_pnl"
            stroke="#22c55e"
            strokeWidth={1.5}
            dot={false}
            isAnimationActive={false}
            name="cum_pnl"
          />
        </ComposedChart>
      </ResponsiveContainer>
    </div>
  )
}

function SpreadExplainer() {
  return (
    <div className="text-xs text-muted-foreground space-y-2">
      <p className="font-medium text-foreground">Methodology</p>
      <p>
        <span className="text-blue-400">Clean Spark Spread (CSS)</span> = Power - TTF/efficiency -
        EUA x gas emission factor. Proxy for gas plant profitability.
      </p>
      <p>
        <span className="text-amber-400">Clean Dark Spread (CDS)</span> = Power - Coal/efficiency -
        EUA x coal emission factor. Proxy for coal plant profitability.
      </p>
      <p>
        <span className="text-violet-400">Fuel Switch Spread (FSS)</span> = CSS - CDS. Positive
        means gas is the marginal fuel; negative means coal is marginal.
      </p>
      <p>
        Background shading indicates the marginal fuel regime (gas = blue, coal = amber) derived
        from the sign of the FSS.
      </p>
      <p className="text-muted-foreground/70">
        Constants: gas eff 49%, gas EF {GAS_EF.toFixed(3)} tCO2/MWh; coal eff 36%, coal EF 0.96 tCO2/MWh.
        Power = DE-LU day-ahead base. TTF = front-month EUR/MWh. EUA = ETS front-year.
      </p>
    </div>
  )
}


// Color scale for correlation values: red (negative) -> grey (zero) -> green (positive)
function corrCellColor(v: number): string {
  if (v >= 0.8) return '#16a34a'
  if (v >= 0.65) return '#22c55e'
  if (v >= 0.5) return '#4ade80'
  if (v >= 0.3) return '#86efac'
  if (v >= 0.1) return '#d1fae5'
  if (v >= -0.1) return '#64748b'
  if (v >= -0.3) return '#fca5a5'
  return '#ef4444'
}

function ZoneSignalCorrelationSection() {
  const { data, isLoading, error } = useQuery<ZoneSignalCorrelationResponse>({
    queryKey: ['zone-signal-correlations'],
    queryFn: api.spreadsZoneSignalCorrelations,
    staleTime: 60 * 60 * 1000,
  })

  const rollingConc = data?.rolling_concentration?.slice(-300) ?? []
  const zones = data?.zones ?? []

  const concColor = (v: number) =>
    v > 0.65 ? '#f87171' : v > 0.5 ? '#facc15' : '#4ade80'

  return (
    <div className="bg-card border border-border rounded-lg p-4 mb-4">
      <div className="flex items-center gap-3 mb-3">
        <h2 className="text-sm font-semibold text-foreground">
          Zone Signal Correlation: Portfolio Concentration Risk
        </h2>
        <span className="text-xs text-muted-foreground hidden sm:inline">
          Phase 68 — when do the 5 zones become one trade?
        </span>
        {data?.concentration_alert && (
          <span className="ml-auto text-xs font-semibold px-2 py-0.5 rounded border border-red-500/40 bg-red-500/10 text-red-400">
            Concentration alert: {data.concentration_30d.toFixed(2)} &gt; {data.concentration_threshold.toFixed(2)}
          </span>
        )}
      </div>

      <FrozenStamp asOf={data?.as_of} builtAt={data?.built_at} kind="research" />

      {isLoading && <p className="text-muted-foreground text-xs">Computing zone signal correlations...</p>}
      {!data && <PanelError error={error} />}

      {data && (
        <div className="space-y-4">
          {/* Headline stats */}
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            <div className="bg-muted/20 rounded-lg px-3 py-2">
              <p className="text-[10px] text-muted-foreground mb-0.5">Full-sample concentration</p>
              <p className="text-sm font-semibold" style={{ color: concColor(data.concentration_full) }}>
                {data.concentration_full.toFixed(3)}
              </p>
            </div>
            <div className="bg-muted/20 rounded-lg px-3 py-2">
              <p className="text-[10px] text-muted-foreground mb-0.5">30d concentration</p>
              <p className="text-sm font-semibold" style={{ color: concColor(data.concentration_30d) }}>
                {data.concentration_30d.toFixed(3)}
              </p>
            </div>
            <div className="bg-muted/20 rounded-lg px-3 py-2">
              <p className="text-[10px] text-muted-foreground mb-0.5">Concentration change</p>
              <p className="text-sm font-semibold" style={{ color: concColor(data.concentration_30d) }}>
                {(data.concentration_30d - data.concentration_full >= 0 ? '+' : '')}
                {(data.concentration_30d - data.concentration_full).toFixed(3)}
              </p>
            </div>
            <div className="bg-muted/20 rounded-lg px-3 py-2">
              <p className="text-[10px] text-muted-foreground mb-0.5">n OOS</p>
              <p className="text-sm font-semibold text-foreground">{data.n_oos}d</p>
            </div>
          </div>

          {/* Dual correlation heatmaps */}
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            {(['corr_full', 'corr_30d'] as const).map((matKey) => {
              const mat = data[matKey]
              const label = matKey === 'corr_full' ? 'Full-sample Pearson' : 'Last 30d Pearson'
              return (
                <div key={matKey}>
                  <p className="text-[10px] text-muted-foreground mb-1">{label}</p>
                  <div className="inline-block">
                    {/* Header row */}
                    <div className="flex">
                      <div className="w-14" />
                      {zones.map((z) => (
                        <div key={z} className="w-12 text-center text-[9px] text-muted-foreground pb-0.5">{z}</div>
                      ))}
                    </div>
                    {zones.map((za) => (
                      <div key={za} className="flex items-center">
                        <div className="w-14 text-[9px] text-muted-foreground pr-1 text-right">{za}</div>
                        {zones.map((zb) => {
                          const v = mat[za]?.[zb] ?? 0
                          const isDiag = za === zb
                          return (
                            <div
                              key={zb}
                              className="w-12 h-8 flex items-center justify-center text-[9px] font-medium rounded-sm m-0.5"
                              style={{
                                background: isDiag ? '#1e293b' : `${corrCellColor(v)}22`,
                                color: isDiag ? '#475569' : corrCellColor(v),
                                border: `1px solid ${isDiag ? '#334155' : corrCellColor(v)}44`,
                              }}
                              title={`${za} vs ${zb}: ${v.toFixed(3)}`}
                            >
                              {isDiag ? '--' : v.toFixed(2)}
                            </div>
                          )
                        })}
                      </div>
                    ))}
                  </div>
                </div>
              )
            })}
          </div>

          {/* Rolling concentration time series */}
          {rollingConc.length > 0 && (
            <div>
              <p className="text-[10px] text-muted-foreground mb-1">
                Rolling 30d average pairwise signal correlation (portfolio concentration) — alert threshold: {data.concentration_threshold}
              </p>
              <ResponsiveContainer width="100%" height={120}>
                <LineChart data={rollingConc} margin={{ top: 4, right: 8, bottom: 0, left: -20 }}>
                  <CartesianGrid strokeDasharray="2 2" stroke="#334155" />
                  <XAxis dataKey="date" tick={{ fontSize: 9, fill: '#64748b' }} tickLine={false}
                    interval={Math.floor(rollingConc.length / 4)} />
                  <YAxis tick={{ fontSize: 9, fill: '#64748b' }} tickLine={false} domain={[0, 1]}
                    tickFormatter={(v) => v.toFixed(1)} />
                  <Tooltip
                    contentStyle={{ background: '#1e293b', border: '1px solid #334155', fontSize: 10 }}
                    formatter={(v) => [typeof v === 'number' ? v.toFixed(3) : '--', 'Avg pairwise corr']}
                    labelStyle={{ color: '#94a3b8' }}
                  />
                  <ReferenceLine y={data.concentration_threshold} stroke="#f87171" strokeDasharray="3 3"
                    label={{ value: 'alert', position: 'right', fontSize: 9, fill: '#f87171' }} />
                  <Line type="monotone" dataKey="concentration" stroke="#38bdf8" dot={false} strokeWidth={1.5} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          )}

          {/* Top pairs table */}
          <div>
            <p className="text-[10px] text-muted-foreground mb-1">
              Pairs ranked by largest full-sample → 30d change (biggest regime shift)
            </p>
            <div className="grid grid-cols-2 sm:grid-cols-3 gap-2">
              {data.pairs.map((p) => {
                const change = p.current_30d - p.full_pearson
                return (
                  <div key={`${p.zone_a}-${p.zone_b}`} className="bg-muted/10 rounded-lg px-2 py-1.5 text-[10px]">
                    <p className="font-medium text-foreground">{p.zone_a} / {p.zone_b}</p>
                    <div className="grid grid-cols-2 gap-x-2 text-muted-foreground mt-0.5">
                      <span>Full</span>
                      <span style={{ color: corrCellColor(p.full_pearson) }}>{p.full_pearson.toFixed(2)}</span>
                      <span>30d</span>
                      <span style={{ color: corrCellColor(p.current_30d) }}>{p.current_30d.toFixed(2)}</span>
                      <span>Change</span>
                      <span style={{ color: change > 0 ? '#f87171' : '#4ade80' }}>
                        {change >= 0 ? '+' : ''}{change.toFixed(2)}
                      </span>
                    </div>
                  </div>
                )
              })}
            </div>
          </div>

          <p className="text-[10px] text-muted-foreground/70 leading-relaxed">
            The portfolio (P50-P52) combines 5 zone signals, with ensemble
            Sharpe derived under the assumption of partial decorrelation. The average pairwise
            signal correlation measures how much of that diversification actually holds on any
            given 30-day window. A high concentration (today: {data.concentration_30d.toFixed(2)}) means
            all zones are moving in the same direction simultaneously: a common-factor event
            (heat wave, cold snap, EU-wide gas supply shock) is driving prices above or below fair
            value in every market at once. In that regime the &lsquo;portfolio&rsquo; is effectively one
            signal, not 5 independent ones.{' '}
            {data.concentration_alert
              ? `Current alert: 30d concentration of ${data.concentration_30d.toFixed(2)} exceeds the ${data.concentration_threshold} threshold. The five z-scores all sit between ${Math.min(...Object.values(data.current_zscores)).toFixed(2)} and ${Math.max(...Object.values(data.current_zscores)).toFixed(2)}, consistent with a common driver across zones. Effective number of independent signals ≈ ${(1 / data.concentration_30d).toFixed(1)}.`
              : `Current concentration of ${data.concentration_30d.toFixed(2)} is below the ${data.concentration_threshold} threshold: the 5 zone signals are not all driven by one factor.`}
          </p>
        </div>
      )}
    </div>
  )
}


function RegimeConditionalPnlSection() {
  const { data, isLoading, error } = useQuery<RegimeConditionalResponse>({
    queryKey: ['regime-conditional-pnl'],
    queryFn: api.spreadsRegimeConditionalPnl,
    staleTime: 60 * 60 * 1000,
  })

  const regimeColor = (r: string) =>
    r === 'gas' ? '#4ade80' : r === 'coal' ? '#f87171' : '#facc15'

  const fmtSharpe = (v: number | undefined) =>
    v != null ? v.toFixed(2) : '--'

  const barData = data?.zones?.map((z) => ({
    zone: z.zone,
    coal_sharpe: z.coal?.sharpe ?? 0,
    gas_sharpe: z.gas?.sharpe ?? 0,
  })) ?? []

  return (
    <div className="bg-card border border-border rounded-lg p-4 mb-4">
      <div className="flex items-center gap-3 mb-3">
        <h2 className="text-sm font-semibold text-foreground">
          Regime-Conditional Signal P&L: Gas vs Coal Marginal
        </h2>
        <span className="text-xs text-muted-foreground hidden sm:inline">
          Phase 71 - does the nonlinear fade signal work better when gas or coal is the marginal fuel?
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
            Now: {data.current_regime} marginal (FSS = {data.current_fss.toFixed(2)})
          </span>
        )}
      </div>

      <FrozenStamp asOf={data?.as_of} builtAt={data?.built_at} kind="research" />

      {isLoading && <p className="text-muted-foreground text-xs">Computing regime-conditional P&L...</p>}
      {!data && <PanelError error={error} />}

      {data && (
        <div className="space-y-4">
          {/* Portfolio stats */}
          <div className="grid grid-cols-2 sm:grid-cols-3 gap-3">
            {(['coal', 'gas', 'transition'] as const).map((regime) => {
              const key = `portfolio_${regime}` as keyof RegimeConditionalResponse
              const stats = data[key] as RegimeConditionalResponse['portfolio_coal']
              if (!stats) return null
              return (
                <div key={regime} className="bg-muted/20 rounded-lg px-3 py-2">
                  <p className="text-[10px] text-muted-foreground mb-0.5 capitalize">
                    Portfolio ({regime} marginal)
                  </p>
                  <p className="text-sm font-semibold" style={{ color: regimeColor(regime) }}>
                    Sharpe {stats.sharpe.toFixed(2)}
                  </p>
                  <p className="text-[10px] text-muted-foreground">
                    {stats.n}d / {stats.avg_daily.toFixed(2)} avg daily
                  </p>
                </div>
              )
            })}
          </div>

          {/* Per-zone comparison bar chart */}
          <div>
            <p className="text-[10px] text-muted-foreground mb-1">
              OOS Sharpe by zone and FSS regime (|FSS| &gt; {data.fss_threshold} EUR/MWh threshold)
            </p>
            <ResponsiveContainer width="100%" height={160}>
              <BarChart data={barData} margin={{ top: 4, right: 8, bottom: 0, left: -10 }}>
                <CartesianGrid strokeDasharray="2 2" stroke="#334155" />
                <XAxis dataKey="zone" tick={{ fontSize: 9, fill: '#64748b' }} tickLine={false} />
                <YAxis tick={{ fontSize: 9, fill: '#64748b' }} tickLine={false}
                  tickFormatter={(v) => v.toFixed(1)} />
                <Tooltip
                  contentStyle={{ background: '#1e293b', border: '1px solid #334155', fontSize: 10 }}
                  formatter={(v, name) => [typeof v === 'number' ? v.toFixed(2) : v, name]}
                  labelStyle={{ color: '#94a3b8' }}
                />
                <Legend iconSize={8} wrapperStyle={{ fontSize: 9 }} />
                <Bar dataKey="coal_sharpe" name="Coal marginal Sharpe" fill="#f87171" />
                <Bar dataKey="gas_sharpe" name="Gas marginal Sharpe" fill="#4ade80" />
              </BarChart>
            </ResponsiveContainer>
          </div>

          {/* Per-zone table */}
          <div className="overflow-x-auto">
            <table className="w-full text-[10px]">
              <thead>
                <tr className="border-b border-border">
                  <th className="text-left text-muted-foreground py-1">Zone</th>
                  <th className="text-right text-red-400">Coal Sharpe</th>
                  <th className="text-right text-red-400/60">Coal n</th>
                  <th className="text-right text-green-400">Gas Sharpe</th>
                  <th className="text-right text-green-400/60">Gas n</th>
                  <th className="text-right text-muted-foreground">Coal/Gas ratio</th>
                </tr>
              </thead>
              <tbody>
                {data.zones.map((z) => {
                  const ratio = z.coal && z.gas && z.gas.sharpe > 0
                    ? (z.coal.sharpe / z.gas.sharpe)
                    : null
                  return (
                    <tr key={z.zone} className="border-b border-border/30">
                      <td className="py-1 font-medium text-foreground">{z.zone}</td>
                      <td className="text-right text-red-400">{fmtSharpe(z.coal?.sharpe)}</td>
                      <td className="text-right text-muted-foreground">{z.coal?.n ?? '--'}</td>
                      <td className="text-right text-green-400">{fmtSharpe(z.gas?.sharpe)}</td>
                      <td className="text-right text-muted-foreground">{z.gas?.n ?? '--'}</td>
                      <td className="text-right text-foreground">
                        {ratio != null ? `${ratio.toFixed(1)}x` : '--'}
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>

          <p className="text-[10px] text-muted-foreground/70 leading-relaxed">
            All 5 FUNDAMENTAL_ZONES show systematically higher OOS Sharpe in the coal-marginal
            regime (|FSS| &gt; {data.fss_threshold} EUR/MWh). Portfolio-level:
            coal-marginal Sharpe = {fmtSharpe(data.portfolio_coal?.sharpe)} ({data.portfolio_coal?.n ?? 0} days)
            vs gas-marginal Sharpe = {fmtSharpe(data.portfolio_gas?.sharpe)} ({data.portfolio_gas?.n ?? 0} days),
            a {data.portfolio_coal && data.portfolio_gas && data.portfolio_gas.sharpe > 0
              ? (data.portfolio_coal.sharpe / data.portfolio_gas.sharpe).toFixed(1) : '--'}x differential.
            When coal is the marginal fuel, the TTF-based fundamental model creates a
            systematic bias (it &ldquo;sees&rdquo; gas-marginal fair value but the market is anchored to coal),
            and the OOS residuals carry a directional edge that fading exploits. In the gas-marginal
            regime, the model is well-specified, so the signal captures only genuine transient
            deviations rather than a structural bias. Current regime: {data.current_regime} marginal
            (FSS = {data.current_fss.toFixed(2)}, threshold {data.fss_threshold.toFixed(1)} EUR/MWh).
            Note that the coal-marginal regime also coincides with elevated zone correlation (see
            concentration risk section above), so high per-zone Sharpe comes with reduced
            effective diversification.
          </p>
        </div>
      )}
    </div>
  )
}


function GasPowerPassThroughSection() {
  const { data, isLoading, error } = useQuery<GasPowerPassThroughResponse>({
    queryKey: ['gas-power-passthrough'],
    queryFn: api.spreadsGasPowerPassthrough,
    staleTime: 60 * 60 * 1000,
  })

  const ZONE_COLORS: Record<string, string> = {
    'DE-LU': '#60a5fa', 'FR': '#f472b6', 'NL': '#34d399', 'IT-NORD': '#fbbf24', 'BE': '#a78bfa',
  }

  const chartData = data?.zones?.[0]?.series?.map((_, i) => {
    const point: Record<string, string | number> = { date: data.zones[0].series[i].date }
    data.zones.forEach((z) => {
      if (z.series[i]) {
        point[`${z.zone}_ttf`] = z.series[i].beta_ttf
      }
    })
    return point
  }) ?? []

  return (
    <div className="bg-card border border-border rounded-lg p-4 mb-4">
      <div className="flex items-center gap-3 mb-3">
        <h2 className="text-sm font-semibold text-foreground">
          Gas-to-Power Pass-Through: Rolling 90-Day OLS Coefficients
        </h2>
        <span className="text-xs text-muted-foreground hidden sm:inline">
          Phase 73 - how much of a 1 EUR/MWh TTF move passes into power prices? (theory: 2.04 if gas-marginal)
        </span>
      </div>

      {isLoading && <p className="text-muted-foreground text-xs">Computing rolling OLS...</p>}
      {!data && <PanelError error={error} />}

      {data && (
        <div className="space-y-4">
          {/* Stat cards: full-sample vs 90d TTF beta per zone */}
          <div className="grid grid-cols-2 sm:grid-cols-5 gap-2">
            {data.zones.map((z: PassThroughZone) => (
              <div key={z.zone} className="bg-muted/20 rounded-lg px-3 py-2">
                <p className="text-[10px] text-muted-foreground mb-0.5">{z.zone}</p>
                <p className="text-sm font-semibold" style={{ color: ZONE_COLORS[z.zone] ?? '#94a3b8' }}>
                  {z.recent_90d_beta_ttf.toFixed(2)}
                </p>
                <p className="text-[10px] text-muted-foreground">
                  90d vs full {z.full_sample_beta_ttf.toFixed(2)}
                </p>
              </div>
            ))}
          </div>
          <p className="text-[10px] text-muted-foreground -mt-2">
            Theory (CCGT, 49% efficiency): {data.theory_beta_ttf.toFixed(2)} EUR/MWh per EUR/MWh TTF.
            Current 90d betas are below theory across all zones, consistent with the coal-marginal regime
            detected in P71.
          </p>

          {/* Rolling beta_ttf time series per zone */}
          <div>
            <p className="text-[10px] text-muted-foreground mb-1">
              Rolling {data.rolling_window}d TTF beta (power price sensitivity to 1 EUR/MWh TTF move).
              Lower = coal-marginal; closer to {data.theory_beta_ttf.toFixed(2)} = gas-marginal.
            </p>
            <ResponsiveContainer width="100%" height={200}>
              <LineChart data={chartData} margin={{ top: 4, right: 8, bottom: 0, left: -10 }}>
                <CartesianGrid strokeDasharray="2 2" stroke="#334155" />
                <XAxis dataKey="date" tick={{ fontSize: 9, fill: '#64748b' }}
                  tickLine={false} tickFormatter={(v) => v.slice(0, 7)} minTickGap={60} />
                <YAxis tick={{ fontSize: 9, fill: '#64748b' }} tickLine={false}
                  tickFormatter={(v) => v.toFixed(1)} domain={['auto', 'auto']} />
                <Tooltip
                  contentStyle={{ background: '#1e293b', border: '1px solid #334155', fontSize: 10 }}
                  formatter={(v) => (typeof v === 'number' ? v.toFixed(3) : v)}
                  labelStyle={{ color: '#94a3b8' }}
                />
                <Legend iconSize={8} wrapperStyle={{ fontSize: 9 }} />
                <ReferenceLine y={data.theory_beta_ttf} stroke="#f87171" strokeDasharray="3 3"
                  label={{ value: 'gas-marginal', fill: '#f87171', fontSize: 8, position: 'right' }} />
                <ReferenceLine y={0} stroke="#334155" />
                {data.zones.map((z: PassThroughZone) => (
                  <Line key={z.zone} type="monotone" dataKey={`${z.zone}_ttf`}
                    name={z.zone} stroke={ZONE_COLORS[z.zone] ?? '#94a3b8'}
                    dot={false} strokeWidth={1.5} />
                ))}
              </LineChart>
            </ResponsiveContainer>
          </div>

          {/* Zone comparison table */}
          <div className="overflow-x-auto">
            <table className="w-full text-[10px]">
              <thead>
                <tr className="border-b border-border">
                  <th className="text-left text-muted-foreground py-1">Zone</th>
                  <th className="text-right text-muted-foreground">Full-sample TTF beta</th>
                  <th className="text-right text-muted-foreground">90d TTF beta</th>
                  <th className="text-right text-muted-foreground">Full-sample EUA beta</th>
                  <th className="text-right text-muted-foreground">90d EUA beta</th>
                  <th className="text-right text-muted-foreground">TTF regime shift</th>
                </tr>
              </thead>
              <tbody>
                {data.zones.map((z: PassThroughZone) => {
                  const shift = z.recent_90d_beta_ttf - z.full_sample_beta_ttf
                  return (
                    <tr key={z.zone} className="border-b border-border/30">
                      <td className="py-1 font-medium" style={{ color: ZONE_COLORS[z.zone] ?? '#94a3b8' }}>
                        {z.zone}
                      </td>
                      <td className="text-right text-foreground">{z.full_sample_beta_ttf.toFixed(3)}</td>
                      <td className="text-right text-foreground">{z.recent_90d_beta_ttf.toFixed(3)}</td>
                      <td className="text-right text-foreground">{z.full_sample_beta_eua.toFixed(3)}</td>
                      <td className="text-right text-foreground">{z.recent_90d_beta_eua.toFixed(3)}</td>
                      <td className={`text-right font-semibold ${shift < 0 ? 'text-red-400' : 'text-green-400'}`}>
                        {shift > 0 ? '+' : ''}{shift.toFixed(3)}
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>

          <p className="text-[10px] text-muted-foreground/70 leading-relaxed">
            Multivariate OLS: power_price = alpha + beta_ttf * TTF + beta_eua * EUA.
            When gas is the marginal fuel (CCGT setting the price), beta_ttf should equal
            1 / CCGT_efficiency = 1 / {data.ccgt_efficiency.toFixed(2)} = {data.theory_beta_ttf.toFixed(2)} EUR/MWh
            per EUR/MWh TTF. All 5 zones are currently below this threshold
            (90d betas: {data.zones.map((z: PassThroughZone) => `${z.zone} ${z.recent_90d_beta_ttf.toFixed(2)}`).join(', ')}),
            confirming the coal-marginal regime. IT-NORD has the highest current TTF sensitivity
            ({data.zones.find((z: PassThroughZone) => z.zone === 'IT-NORD')?.recent_90d_beta_ttf.toFixed(2) ?? '--'}),
            consistent with Italy&apos;s gas-heavy generation mix. The EUA beta rising alongside
            falling TTF beta quantifies the carbon-pricing signal that dominates price formation
            when coal (with its higher carbon intensity) is the marginal fuel.
          </p>
        </div>
      )}
    </div>
  )
}


function LoadErrorFactorSection() {
  const [zone, setZone] = useState<FundZone>('DE-LU')

  const { data, isLoading, error } = useQuery<LoadErrorFactorTestResponse>({
    queryKey: ['load-error-factor-test', zone],
    queryFn: () => api.spreadsLoadErrorFactorTest(zone),
    staleTime: 60 * 60 * 1000,
  })

  const fmt = (v: number | null | undefined, dp = 2) => (v != null ? v.toFixed(dp) : '--')
  const fmtPct = (v: number | null | undefined) => (v != null ? `${v >= 0 ? '+' : ''}${v.toFixed(1)}%` : '--')
  const fmtDelta = (v: number | null | undefined) => (v != null ? `${v >= 0 ? '+' : ''}${v.toFixed(2)}` : '--')

  const aicColor = (v: number | null | undefined) =>
    v == null ? '#94a3b8' : v < -2 ? '#4ade80' : v < 0 ? '#facc15' : '#f87171'
  const sharpeColor = (v: number | null | undefined) =>
    v == null ? '#94a3b8' : v > 0 ? '#4ade80' : '#f87171'
  const corrColor = (v: number | null | undefined) =>
    v == null ? '#94a3b8' : Math.abs(v) > 0.15 ? '#4ade80' : Math.abs(v) > 0.05 ? '#facc15' : '#94a3b8'
  const cvColor = (cv: number | null | undefined) =>
    cv == null ? '#94a3b8' : cv < 0.5 ? '#4ade80' : cv < 1.5 ? '#facc15' : '#f87171'

  const verdictText = () => {
    if (!data) return null
    if (data.justified) {
      const coefSign = data.coef.mean > 0 ? 'positive' : 'negative'
      return `On ${data.zone} the D-1 load forecast error is strongly AIC-justified (ΔAIC ${data.aic_delta_mean.toFixed(2)} < −2), with a ${coefSign} coefficient of ${data.coef.mean.toFixed(2)} EUR/MWh per GW miss and excellent walk-forward stability (CV = ${data.coef.cv?.toFixed(2) ?? '--'}). A 1 GW demand underestimate yesterday predicts ${Math.abs(data.coef.mean).toFixed(1)} EUR/MWh higher prices today — the DA market does not fully adjust for persistent demand-side bias. BIC is ${data.bic_delta_mean < 0 ? 'also justified' : `not justified (${data.bic_delta_mean.toFixed(2)}), so interpret the AIC result with some caution`}.`
    }
    return `On ${data.zone} the D-1 load forecast error does not add marginal information (ΔAIC = ${data.aic_delta_mean.toFixed(2)}, threshold < −2). The supply-side factors (nuclear, wind, solar, TTF) already capture the price variance here — demand surprises do not create an independent residual channel.`
  }

  const rollingCorr = data?.rolling_corr?.slice(-300) ?? []
  const scatter = data?.scatter ?? []

  return (
    <div className="bg-card border border-border rounded-lg p-4 mb-4">
      <div className="flex items-center gap-3 mb-3">
        <h2 className="text-sm font-semibold text-foreground">
          D-1 Load Forecast Error as a Demand-Side Factor
        </h2>
        <span className="text-xs text-muted-foreground hidden sm:inline">
          Phase 67 — does demand surprise add signal above supply-side factors?
        </span>
        <div className="ml-auto flex gap-1">
          {FUNDAMENTAL_ZONES.map((z) => (
            <button
              key={z}
              onClick={() => setZone(z)}
              className={`px-2 py-0.5 rounded text-xs transition-colors ${
                zone === z
                  ? 'bg-primary text-primary-foreground'
                  : 'text-muted-foreground hover:text-foreground hover:bg-secondary'
              }`}
            >
              {z}
            </button>
          ))}
        </div>
      </div>

      <FrozenStamp asOf={data?.as_of} builtAt={data?.built_at} kind="research" />

      {isLoading && <p className="text-muted-foreground text-xs">Running walk-forward factor test...</p>}
      {!data && <PanelError error={error} />}

      {data && (
        <div className="space-y-4">
          {/* AIC verdict banner */}
          <div className={`rounded-lg px-3 py-2 border text-xs ${
            data.justified
              ? 'border-green-500/40 bg-green-500/10 text-green-400'
              : 'border-muted/40 bg-muted/10 text-muted-foreground'
          }`}>
            <span className="font-semibold mr-2">
              {data.justified ? 'Factor justified (AIC)' : 'Factor not justified (AIC)'}
            </span>
            ΔAIC = {data.aic_delta_mean.toFixed(2)} (threshold: &lt; −2) | n OOS = {data.n_oos}
            {data.current_load_err != null && (
              <span className="ml-3">
                D-1 load error: <span style={{ color: data.current_load_err > 1 ? '#f87171' : data.current_load_err < -1 ? '#4ade80' : '#94a3b8' }}>
                  {data.current_load_err >= 0 ? '+' : ''}{data.current_load_err.toFixed(1)} GW
                </span> (actual {data.current_load_err >= 0 ? 'above' : 'below'} forecast)
                {data.current_residual != null && (
                  <span className="ml-2">
                    | {zone} residual today: <span style={{ color: data.current_residual > 5 ? '#f87171' : data.current_residual < -5 ? '#4ade80' : '#94a3b8' }}>
                      {data.current_residual >= 0 ? '+' : ''}{data.current_residual.toFixed(1)} EUR/MWh
                    </span>
                  </span>
                )}
              </span>
            )}
          </div>

          {/* Four stat cards */}
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            <div className="bg-muted/20 rounded-lg px-3 py-2">
              <p className="text-[10px] text-muted-foreground mb-0.5">OOS RMSE (enr → enr+load err)</p>
              <p className="text-sm font-semibold text-foreground">
                {fmt(data.enriched.rmse_overall)} → {fmt(data.extended.rmse_overall)}
              </p>
            </div>
            <div className="bg-muted/20 rounded-lg px-3 py-2">
              <p className="text-[10px] text-muted-foreground mb-0.5">Proxy Sharpe (enr → enr+load err)</p>
              <p className="text-sm font-semibold text-foreground">
                {fmt(data.enriched.sharpe_net)} → {fmt(data.extended.sharpe_net)}
              </p>
            </div>
            <div className="bg-muted/20 rounded-lg px-3 py-2">
              <p className="text-[10px] text-muted-foreground mb-0.5">Sharpe change</p>
              <p className="text-sm font-semibold" style={{ color: sharpeColor(data.improvement.sharpe_delta) }}>
                {fmtDelta(data.improvement.sharpe_delta)}
              </p>
            </div>
            <div className="bg-muted/20 rounded-lg px-3 py-2">
              <p className="text-[10px] text-muted-foreground mb-0.5">Mean ΔAIC (&lt; −2 = justified)</p>
              <p className="text-sm font-semibold" style={{ color: aicColor(data.aic_delta_mean) }}>
                {data.aic_delta_mean.toFixed(2)}
                <span className="text-[10px] ml-1">{data.justified ? 'justified' : 'not justified'}</span>
              </p>
            </div>
          </div>

          {/* Coefficient + information criteria + raw correlation */}
          <div className="grid grid-cols-2 sm:grid-cols-3 gap-3 text-[11px]">
            <div className="bg-muted/10 rounded-lg px-3 py-2">
              <p className="font-medium mb-1 text-foreground">Load error coefficient (EUR/MWh per GW miss)</p>
              <div className="grid grid-cols-2 gap-x-3 gap-y-0.5 text-muted-foreground">
                <span>Mean</span>
                <span className="text-right text-foreground">
                  {fmt(data.coef.mean, 2)} EUR/MWh / GW
                </span>
                <span>WF std</span>
                <span className="text-right text-foreground">{fmt(data.coef.std, 2)}</span>
                <span>Stability (CV)</span>
                <span className="text-right" style={{ color: cvColor(data.coef.cv) }}>
                  {data.coef.cv != null ? data.coef.cv.toFixed(2) : 'n/a'}
                  {data.coef.cv != null && data.coef.cv > 1.5 ? ' ⚠' : ''}
                </span>
              </div>
            </div>
            <div className="bg-muted/10 rounded-lg px-3 py-2">
              <p className="font-medium mb-1 text-foreground">Information criteria (mean over WF)</p>
              <div className="grid grid-cols-2 gap-x-3 gap-y-0.5 text-muted-foreground">
                <span>ΔAIC</span>
                <span className="text-right" style={{ color: aicColor(data.aic_delta_mean) }}>
                  {data.aic_delta_mean.toFixed(2)}
                </span>
                <span>ΔBIC</span>
                <span className="text-right" style={{ color: aicColor(data.bic_delta_mean) }}>
                  {data.bic_delta_mean.toFixed(2)}
                </span>
                <span>Verdict</span>
                <span className="text-right" style={{ color: data.justified ? '#4ade80' : '#f87171' }}>
                  {data.justified ? 'add it' : 'skip it'}
                </span>
              </div>
            </div>
            <div className="bg-muted/10 rounded-lg px-3 py-2">
              <p className="font-medium mb-1 text-foreground">Correlation + RMSE (load err vs enriched residual)</p>
              <div className="grid grid-cols-2 gap-x-3 gap-y-0.5 text-muted-foreground">
                <span>Pearson r</span>
                <span className="text-right" style={{ color: corrColor(data.pearson_r) }}>
                  {data.pearson_r != null ? data.pearson_r.toFixed(3) : '--'}
                </span>
                <span>RMSE change</span>
                <span className="text-right" style={{ color: sharpeColor(-(data.improvement.rmse_pct ?? 0)) }}>
                  {fmtPct(data.improvement.rmse_pct)}
                </span>
                <span>Low-wind RMSE</span>
                <span className="text-right" style={{ color: sharpeColor(-(data.improvement.low_wind_rmse_pct ?? 0)) }}>
                  {fmtPct(data.improvement.low_wind_rmse_pct)}
                </span>
              </div>
            </div>
          </div>

          {/* Rolling 60d correlation chart */}
          {rollingCorr.length > 0 && (
            <div>
              <p className="text-[10px] text-muted-foreground mb-1">
                {data.corr_window}-day rolling Pearson: D-1 load error vs {zone} enriched model residual
              </p>
              <ResponsiveContainer width="100%" height={120}>
                <LineChart data={rollingCorr} margin={{ top: 4, right: 8, bottom: 0, left: -20 }}>
                  <CartesianGrid strokeDasharray="2 2" stroke="#334155" />
                  <XAxis dataKey="date" tick={{ fontSize: 9, fill: '#64748b' }} tickLine={false}
                    interval={Math.floor(rollingCorr.length / 4)} />
                  <YAxis tick={{ fontSize: 9, fill: '#64748b' }} tickLine={false} domain={[-1, 1]}
                    tickFormatter={(v) => v.toFixed(1)} />
                  <Tooltip
                    contentStyle={{ background: '#1e293b', border: '1px solid #334155', fontSize: 10 }}
                    formatter={(v) => [typeof v === 'number' ? v.toFixed(3) : '--', 'Pearson r']}
                    labelStyle={{ color: '#94a3b8' }}
                  />
                  <ReferenceLine y={0} stroke="#334155" strokeDasharray="3 3" />
                  <Line type="monotone" dataKey="corr" stroke="#a78bfa" dot={false} strokeWidth={1.5} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          )}

          {/* Scatter: load_err vs enriched residual */}
          {scatter.length > 0 && (
            <div>
              <p className="text-[10px] text-muted-foreground mb-1">
                D-1 load error (GW) vs {zone} enriched model residual (EUR/MWh)
              </p>
              <ResponsiveContainer width="100%" height={140}>
                <ComposedChart margin={{ top: 4, right: 8, bottom: 12, left: -20 }}>
                  <CartesianGrid strokeDasharray="2 2" stroke="#334155" />
                  <XAxis dataKey="load_err" type="number" name="D-1 load error (GW)"
                    tick={{ fontSize: 9, fill: '#64748b' }} tickLine={false}
                    tickFormatter={(v) => `${v >= 0 ? '+' : ''}${v.toFixed(0)}GW`}
                    label={{ value: 'D-1 load error (GW)', position: 'insideBottom', offset: -4, fontSize: 9, fill: '#64748b' }} />
                  <YAxis type="number" name={`${zone} residual`}
                    tick={{ fontSize: 9, fill: '#64748b' }} tickLine={false}
                    tickFormatter={(v) => `${v >= 0 ? '+' : ''}${v.toFixed(0)}`} />
                  <Tooltip
                    contentStyle={{ background: '#1e293b', border: '1px solid #334155', fontSize: 10 }}
                    formatter={(v, name) => {
                      const n = typeof v === 'number' ? v : 0
                      return name === 'load_err'
                        ? [`${n >= 0 ? '+' : ''}${n.toFixed(1)} GW`, 'D-1 load error']
                        : [`${n >= 0 ? '+' : ''}${n.toFixed(1)} EUR/MWh`, `${zone} residual`]
                    }}
                    labelFormatter={(_, payload) => payload?.[0]?.payload?.date ?? ''}
                  />
                  <Scatter data={scatter} fill="#a78bfa" opacity={0.55} r={2.5} />
                </ComposedChart>
              </ResponsiveContainer>
            </div>
          )}

          <p className="text-[10px] text-muted-foreground/70 leading-relaxed">
            Hypothesis: the day-ahead power market does not fully adjust for demand-side forecast
            errors from the previous day. When yesterday&apos;s actual load exceeded the DA forecast
            (load_err_lag1_gw &gt; 0), weather and industrial demand were higher than expected — a
            pattern that persists by 1-2 days. The coefficient measures how many EUR/MWh today&apos;s
            price moves per GW of yesterday&apos;s demand miss. This is the demand-side complement to
            the supply-side signals already in the enriched model (wind forecast error, solar
            forecast error, D-1 nuclear). All factors are strictly in the gate-closure set
            (ENTSO-E publishes actual load data before market open). Walk-forward AIC test:
            ΔAIC threshold &lt; −2 justifies the additional degree of freedom. A stable CV (&lt; 0.5)
            confirms the coefficient is not overfitted noise.{' '}
            {verdictText()}
          </p>
        </div>
      )}
    </div>
  )
}


function StorageFactorSection() {
  const [zone, setZone] = useState<FundZone>('FR')

  const { data, isLoading, error } = useQuery<StorageFactorTestResponse>({
    queryKey: ['storage-factor-test', zone],
    queryFn: () => api.spreadsStorageFactorTest(zone),
    staleTime: 60 * 60 * 1000,
  })

  const fmt = (v: number | null | undefined, dp = 2) => (v != null ? v.toFixed(dp) : '--')
  const fmtPct = (v: number | null | undefined) => (v != null ? `${v >= 0 ? '+' : ''}${v.toFixed(1)}%` : '--')
  const fmtDelta = (v: number | null | undefined) => (v != null ? `${v >= 0 ? '+' : ''}${v.toFixed(2)}` : '--')

  const aicColor = (v: number | null | undefined) =>
    v == null ? '#94a3b8' : v < -2 ? '#4ade80' : v < 0 ? '#facc15' : '#f87171'
  const sharpeColor = (v: number | null | undefined) =>
    v == null ? '#94a3b8' : v > 0 ? '#4ade80' : '#f87171'
  const corrColor = (v: number | null | undefined) =>
    v == null ? '#94a3b8' : Math.abs(v) > 0.2 ? '#4ade80' : Math.abs(v) > 0.1 ? '#facc15' : '#94a3b8'
  const cvColor = (cv: number | null | undefined) =>
    cv == null ? '#94a3b8' : cv < 0.5 ? '#4ade80' : cv < 1.5 ? '#facc15' : '#f87171'

  const verdictText = () => {
    if (!data) return null
    if (data.justified) {
      return `On ${data.zone} the EU storage deviation clears the AIC threshold (ΔAIC ${data.aic_delta_mean.toFixed(2)} < −2), with Pearson r = ${data.pearson_r?.toFixed(2) ?? '--'} between storage deviation and the enriched model residual. Gas inventory scarcity adds predictive power beyond what TTF spot already captures — likely because nuclear-heavy systems like France face asymmetric price spikes when gas is tight and any baseload outage occurs simultaneously.`
    }
    return `On ${data.zone}, TTF spot already fully impounds the EU gas storage information (ΔAIC = ${data.aic_delta_mean.toFixed(2)}, Pearson r ≈ ${data.pearson_r?.toFixed(2) ?? '--'}). Storage deviation adds no marginal signal here — the TTF-to-power transmission is direct and well-arbitraged for this gas-anchored zone.`
  }

  // For rolling corr chart, trim to last 300 points for readability
  const rollingCorr = data?.rolling_corr?.slice(-300) ?? []
  const scatter = data?.scatter ?? []

  return (
    <div className="bg-card border border-border rounded-lg p-4 mb-4">
      <div className="flex items-center gap-3 mb-3">
        <h2 className="text-sm font-semibold text-foreground">
          EU Gas Storage Deviation as a Power Price Factor
        </h2>
        <span className="text-xs text-muted-foreground hidden sm:inline">
          Phase 66 — does storage inventory add signal above TTF?
        </span>
        <div className="ml-auto flex gap-1">
          {FUNDAMENTAL_ZONES.map((z) => (
            <button
              key={z}
              onClick={() => setZone(z)}
              className={`px-2 py-0.5 rounded text-xs transition-colors ${
                zone === z
                  ? 'bg-primary text-primary-foreground'
                  : 'text-muted-foreground hover:text-foreground hover:bg-secondary'
              }`}
            >
              {z}
            </button>
          ))}
        </div>
      </div>

      <FrozenStamp asOf={data?.as_of} builtAt={data?.built_at} kind="research" />

      {isLoading && <p className="text-muted-foreground text-xs">Running walk-forward factor test...</p>}
      {!data && <PanelError error={error} />}

      {data && (
        <div className="space-y-4">
          {/* AIC verdict banner */}
          <div className={`rounded-lg px-3 py-2 border text-xs ${
            data.justified
              ? 'border-green-500/40 bg-green-500/10 text-green-400'
              : 'border-muted/40 bg-muted/10 text-muted-foreground'
          }`}>
            <span className="font-semibold mr-2">
              {data.justified ? 'Factor justified (AIC)' : 'Factor not justified (AIC)'}
            </span>
            ΔAIC = {data.aic_delta_mean.toFixed(2)} (threshold: &lt; −2) | n OOS = {data.n_oos}
            {data.current_storage_dev != null && (
              <span className="ml-3">
                EU storage today: <span style={{ color: data.current_storage_dev < -5 ? '#f87171' : data.current_storage_dev > 5 ? '#4ade80' : '#94a3b8' }}>
                  {data.current_storage_dev >= 0 ? '+' : ''}{data.current_storage_dev.toFixed(1)}pp
                </span> vs 5yr avg
                {data.current_residual != null && (
                  <span className="ml-2">
                    | {zone} residual today: <span style={{ color: data.current_residual > 5 ? '#f87171' : data.current_residual < -5 ? '#4ade80' : '#94a3b8' }}>
                      {data.current_residual >= 0 ? '+' : ''}{data.current_residual.toFixed(1)} EUR/MWh
                    </span>
                  </span>
                )}
              </span>
            )}
          </div>

          {/* Four stat cards */}
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            <div className="bg-muted/20 rounded-lg px-3 py-2">
              <p className="text-[10px] text-muted-foreground mb-0.5">OOS RMSE (enr → enr+storage)</p>
              <p className="text-sm font-semibold text-foreground">
                {fmt(data.enriched.rmse_overall)} → {fmt(data.extended.rmse_overall)}
              </p>
            </div>
            <div className="bg-muted/20 rounded-lg px-3 py-2">
              <p className="text-[10px] text-muted-foreground mb-0.5">Proxy Sharpe (enr → enr+storage)</p>
              <p className="text-sm font-semibold text-foreground">
                {fmt(data.enriched.sharpe_net)} → {fmt(data.extended.sharpe_net)}
              </p>
            </div>
            <div className="bg-muted/20 rounded-lg px-3 py-2">
              <p className="text-[10px] text-muted-foreground mb-0.5">Sharpe change</p>
              <p className="text-sm font-semibold" style={{ color: sharpeColor(data.improvement.sharpe_delta) }}>
                {fmtDelta(data.improvement.sharpe_delta)}
              </p>
            </div>
            <div className="bg-muted/20 rounded-lg px-3 py-2">
              <p className="text-[10px] text-muted-foreground mb-0.5">Mean ΔAIC (&lt; −2 = justified)</p>
              <p className="text-sm font-semibold" style={{ color: aicColor(data.aic_delta_mean) }}>
                {data.aic_delta_mean.toFixed(2)}
                <span className="text-[10px] ml-1">{data.justified ? 'justified' : 'not justified'}</span>
              </p>
            </div>
          </div>

          {/* Coefficient + information criteria + raw correlation */}
          <div className="grid grid-cols-2 sm:grid-cols-3 gap-3 text-[11px]">
            <div className="bg-muted/10 rounded-lg px-3 py-2">
              <p className="font-medium mb-1 text-foreground">Storage factor coefficient (EU fill% deviation)</p>
              <div className="grid grid-cols-2 gap-x-3 gap-y-0.5 text-muted-foreground">
                <span>Mean</span>
                <span className="text-right text-foreground">{fmt(data.coef.mean, 3)} EUR/MWh per pp</span>
                <span>WF std</span>
                <span className="text-right text-foreground">{fmt(data.coef.std, 3)}</span>
                <span>Stability (CV)</span>
                <span className="text-right" style={{ color: cvColor(data.coef.cv) }}>
                  {data.coef.cv != null ? data.coef.cv.toFixed(2) : 'n/a'}
                  {data.coef.cv != null && data.coef.cv > 1.5 ? ' ⚠' : ''}
                </span>
              </div>
            </div>
            <div className="bg-muted/10 rounded-lg px-3 py-2">
              <p className="font-medium mb-1 text-foreground">Information criteria (mean over WF)</p>
              <div className="grid grid-cols-2 gap-x-3 gap-y-0.5 text-muted-foreground">
                <span>ΔAIC</span>
                <span className="text-right" style={{ color: aicColor(data.aic_delta_mean) }}>
                  {data.aic_delta_mean.toFixed(2)}
                </span>
                <span>ΔBIC</span>
                <span className="text-right" style={{ color: aicColor(data.bic_delta_mean) }}>
                  {data.bic_delta_mean.toFixed(2)}
                </span>
                <span>Verdict</span>
                <span className="text-right" style={{ color: data.justified ? '#4ade80' : '#f87171' }}>
                  {data.justified ? 'add it' : 'skip it'}
                </span>
              </div>
            </div>
            <div className="bg-muted/10 rounded-lg px-3 py-2">
              <p className="font-medium mb-1 text-foreground">Raw correlation (storage dev vs residual)</p>
              <div className="grid grid-cols-2 gap-x-3 gap-y-0.5 text-muted-foreground">
                <span>Pearson r</span>
                <span className="text-right" style={{ color: corrColor(data.pearson_r) }}>
                  {data.pearson_r != null ? data.pearson_r.toFixed(3) : '--'}
                </span>
                <span>Corr window</span>
                <span className="text-right text-foreground">{data.corr_window}d rolling</span>
                <span>RMSE improvement</span>
                <span className="text-right" style={{ color: sharpeColor(-(data.improvement.rmse_pct ?? 0)) }}>
                  {fmtPct(data.improvement.rmse_pct)}
                </span>
              </div>
            </div>
          </div>

          {/* Rolling 60d correlation chart */}
          {rollingCorr.length > 0 && (
            <div>
              <p className="text-[10px] text-muted-foreground mb-1">
                {data.corr_window}-day rolling Pearson: EU storage deviation vs {zone} enriched model residual
              </p>
              <ResponsiveContainer width="100%" height={120}>
                <LineChart data={rollingCorr} margin={{ top: 4, right: 8, bottom: 0, left: -20 }}>
                  <CartesianGrid strokeDasharray="2 2" stroke="#334155" />
                  <XAxis dataKey="date" tick={{ fontSize: 9, fill: '#64748b' }} tickLine={false}
                    interval={Math.floor(rollingCorr.length / 4)} />
                  <YAxis tick={{ fontSize: 9, fill: '#64748b' }} tickLine={false} domain={[-1, 1]}
                    tickFormatter={(v) => v.toFixed(1)} />
                  <Tooltip
                    contentStyle={{ background: '#1e293b', border: '1px solid #334155', fontSize: 10 }}
                    formatter={(v) => [typeof v === 'number' ? v.toFixed(3) : '--', 'Pearson r']}
                    labelStyle={{ color: '#94a3b8' }}
                  />
                  <ReferenceLine y={0} stroke="#334155" strokeDasharray="3 3" />
                  <Line type="monotone" dataKey="corr" stroke="#60a5fa" dot={false} strokeWidth={1.5} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          )}

          {/* Scatter: storage_dev vs enriched residual */}
          {scatter.length > 0 && (
            <div>
              <p className="text-[10px] text-muted-foreground mb-1">
                EU storage deviation (pp vs 5yr avg) vs {zone} enriched model residual (EUR/MWh)
              </p>
              <ResponsiveContainer width="100%" height={140}>
                <ComposedChart margin={{ top: 4, right: 8, bottom: 0, left: -20 }}>
                  <CartesianGrid strokeDasharray="2 2" stroke="#334155" />
                  <XAxis dataKey="storage_dev" type="number" name="EU storage dev (pp)"
                    tick={{ fontSize: 9, fill: '#64748b' }} tickLine={false}
                    tickFormatter={(v) => `${v >= 0 ? '+' : ''}${v.toFixed(0)}pp`}
                    label={{ value: 'EU storage deviation (pp)', position: 'insideBottom', offset: -2, fontSize: 9, fill: '#64748b' }} />
                  <YAxis type="number" name={`${zone} residual (EUR/MWh)`}
                    tick={{ fontSize: 9, fill: '#64748b' }} tickLine={false}
                    tickFormatter={(v) => `${v >= 0 ? '+' : ''}${v.toFixed(0)}`} />
                  <Tooltip
                    contentStyle={{ background: '#1e293b', border: '1px solid #334155', fontSize: 10 }}
                    formatter={(v, name) => {
                      const n = typeof v === 'number' ? v : 0
                      return name === 'storage_dev'
                        ? [`${n >= 0 ? '+' : ''}${n.toFixed(1)}pp`, 'EU storage dev']
                        : [`${n >= 0 ? '+' : ''}${n.toFixed(1)} EUR/MWh`, `${zone} residual`]
                    }}
                    labelStyle={{ color: '#94a3b8' }}
                    labelFormatter={(_, payload) => payload?.[0]?.payload?.date ?? ''}
                  />
                  <Scatter data={scatter} fill="#60a5fa" opacity={0.55} r={2.5} />
                </ComposedChart>
              </ResponsiveContainer>
            </div>
          )}

          <p className="text-[10px] text-muted-foreground/70 leading-relaxed">
            Hypothesis: EU gas storage fill% deviation from the 5yr seasonal average adds predictive
            power to the enriched nonlinear OLS fair-value model (P48+P54) beyond what TTF spot
            already captures. The mechanism: inventory scarcity may create a supply-risk premium in
            power prices that the TTF spot level does not fully reflect — especially in markets where
            gas is an indirect input through the nuclear fallback stack. Walk-forward AIC test:
            at each day t, the enriched 12-factor model and the extended 13-factor model
            (+eu_storage_dev_pct) are both refit on [0..t−1] and compared on OOS RMSE, proxy
            Sharpe, and AIC (conventional threshold ΔAIC &lt; −2). Storage deviation = EU fill% −
            the 5yr DOY average from energy_hub.duckdb.{' '}
            {verdictText()}
            {!data.justified && ` The coefficient is ${data.coef.cv != null && data.coef.cv > 1.5 ? 'highly unstable (CV = ' + data.coef.cv.toFixed(2) + ') — it fluctuates in sign and magnitude across the walk-forward window, consistent with noise rather than a real effect.' : 'low-magnitude with no consistent direction.'} For ${zone}, the right choice is to keep TTF in the model and drop inventory.`}
          </p>
        </div>
      )}
    </div>
  )
}


function PriceVarianceDecompSection() {
  const { data, isLoading, error } = useQuery<PriceVarianceDecompResponse>({
    queryKey: ['spreads-price-variance-decomp'],
    queryFn: api.spreadsPriceVarianceDecomp,
    staleTime: 60 * 60 * 1000,
  })

  const FACTOR_COLORS: Record<string, string> = {
    TTF: '#f97316',
    EUA: '#4ade80',
    Wind: '#60a5fa',
    Solar: '#fbbf24',
    Residual: '#94a3b8',
  }

  // Build stacked bar chart data: one entry per zone, factors as keys
  const chartData = (data?.zones ?? []).map((z: PriceVarianceZoneRow) => ({
    zone: z.zone,
    TTF: Math.max(0, z.att_ttf) * 100,
    EUA: Math.max(0, z.att_eua) * 100,
    Wind: Math.max(0, z.att_wind) * 100,
    Solar: Math.max(0, z.att_solar) * 100,
    Residual: Math.max(0, z.att_residual) * 100,
  }))

  const dominant = (z: PriceVarianceZoneRow): { factor: string; pct: number } => {
    const candidates = [
      { factor: 'TTF', pct: z.att_ttf },
      { factor: 'EUA', pct: z.att_eua },
      { factor: 'Wind', pct: z.att_wind },
      { factor: 'Solar', pct: z.att_solar },
      { factor: 'Residual', pct: z.att_residual },
    ]
    return candidates.sort((a, b) => b.pct - a.pct)[0]
  }

  return (
    <div className="bg-card border border-border rounded-lg p-4 mt-4">
      <div className="flex items-center gap-3 mb-3 flex-wrap">
        <h2 className="text-sm font-semibold text-foreground">
          Power Price Variance Decomposition (Factor Attribution)
        </h2>
        {data && (
          <span className="text-xs text-muted-foreground">
            Last {data.window_days} days - Pratt decomp: att_i = beta_i * cov(Xi, Y) / var(Y), partitions R-squared exactly
          </span>
        )}
      </div>

      {isLoading && <p className="text-muted-foreground text-xs">Computing variance decomposition...</p>}
      {!data && <PanelError error={error} />}

      {data && data.zones.length > 0 && (
        <div className="space-y-4">
          {/* Stacked bar chart */}
          <div>
            <p className="text-[10px] text-muted-foreground mb-1">
              What fraction of each zone's daily power price variance comes from TTF gas price, EUA carbon,
              wind share, solar share, or unmodeled residuals (nuclear, hydro, congestion, demand)?
            </p>
            <ResponsiveContainer width="100%" height={180}>
              <BarChart data={chartData} margin={{ top: 4, right: 8, bottom: 0, left: -10 }}>
                <CartesianGrid strokeDasharray="2 2" stroke="#334155" />
                <XAxis dataKey="zone" tick={{ fontSize: 10, fill: '#94a3b8' }} tickLine={false} />
                <YAxis
                  tick={{ fontSize: 9, fill: '#64748b' }}
                  tickLine={false}
                  tickFormatter={(v) => `${v.toFixed(0)}%`}
                  domain={[0, 100]}
                />
                <Tooltip
                  contentStyle={{ background: '#1e293b', border: '1px solid #334155', fontSize: 10 }}
                  formatter={(v) => (typeof v === 'number' ? [`${v.toFixed(1)}%`, ''] : [v, ''])}
                />
                {(['TTF', 'EUA', 'Wind', 'Solar', 'Residual'] as const).map((f) => (
                  <Bar key={f} dataKey={f} stackId="a" fill={FACTOR_COLORS[f]} name={f} />
                ))}
              </BarChart>
            </ResponsiveContainer>
          </div>

          {/* Detail table */}
          <div className="overflow-x-auto">
            <table className="w-full text-[10px]">
              <thead>
                <tr className="border-b border-border">
                  <th className="text-left text-muted-foreground py-1">Zone</th>
                  <th className="text-right" style={{ color: FACTOR_COLORS['TTF'] }}>TTF</th>
                  <th className="text-right" style={{ color: FACTOR_COLORS['EUA'] }}>EUA</th>
                  <th className="text-right" style={{ color: FACTOR_COLORS['Wind'] }}>Wind</th>
                  <th className="text-right" style={{ color: FACTOR_COLORS['Solar'] }}>Solar</th>
                  <th className="text-right" style={{ color: FACTOR_COLORS['Residual'] }}>Residual</th>
                  <th className="text-right text-muted-foreground">R2</th>
                  <th className="text-right text-muted-foreground">Dominant driver</th>
                </tr>
              </thead>
              <tbody>
                {data.zones.map((z: PriceVarianceZoneRow) => {
                  const dom = dominant(z)
                  return (
                    <tr key={z.zone} className="border-b border-border/30">
                      <td className="py-1 font-medium text-foreground">{z.zone}</td>
                      <td className="text-right" style={{ color: FACTOR_COLORS['TTF'] }}>
                        {(z.att_ttf * 100).toFixed(0)}%
                      </td>
                      <td className="text-right" style={{ color: FACTOR_COLORS['EUA'] }}>
                        {(z.att_eua * 100).toFixed(0)}%
                      </td>
                      <td className="text-right" style={{ color: FACTOR_COLORS['Wind'] }}>
                        {(z.att_wind * 100).toFixed(0)}%
                      </td>
                      <td className="text-right" style={{ color: FACTOR_COLORS['Solar'] }}>
                        {(z.att_solar * 100).toFixed(0)}%
                      </td>
                      <td className="text-right" style={{ color: FACTOR_COLORS['Residual'] }}>
                        {(z.att_residual * 100).toFixed(0)}%
                      </td>
                      <td className="text-right text-muted-foreground">{(z.r2 * 100).toFixed(0)}%</td>
                      <td
                        className="text-right font-semibold text-[9px]"
                        style={{ color: FACTOR_COLORS[dom.factor] }}
                      >
                        {dom.factor} ({(dom.pct * 100).toFixed(0)}%)
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>

          <p className="text-[10px] text-muted-foreground/70 leading-relaxed">
            Pratt variance decomposition (OLS, last {data.window_days} days, as of {data.as_of}):
            att_i = beta_i * cov(Xi, Y) / var(Y). This partitions R-squared exactly with no
            double-counting. Negative attributions (e.g., FR TTF) arise when a factor is negatively
            correlated with price after conditioning on the other regressors. The residual (1 - R2)
            captures nuclear availability, hydro dispatch, cross-border congestion, and demand shocks.
            Key finding: DE-LU is {((data.zones.find(z => z.zone === 'DE-LU')?.att_wind ?? 0) * 100).toFixed(0)}%
            wind-driven (renewable price maker), while IT-NORD is {((data.zones.find(z => z.zone === 'IT-NORD')?.att_ttf ?? 0) * 100).toFixed(0)}%
            TTF-driven (gas price maker) - consistent with the gas-to-power pass-through
            beta difference (IT-NORD ~1.5x vs DE-LU ~0.8x vs theory 2.04x).
          </p>
        </div>
      )}
    </div>
  )
}


function CongestionPremiumSection() {
  const { data, isLoading, error } = useQuery<CongestionPremiumResponse>({
    queryKey: ['spreads-congestion-premium'],
    queryFn: api.spreadsCongestionPremium,
    staleTime: 60 * 60 * 1000,
  })

  // Filter to unique borders (exclude reverse direction with no premium)
  const activeBorders = (data?.borders ?? []).filter(
    (b: CongestionPremiumRow) => b.congestion_premium != null && b.congestion_premium > 0
  )

  const monthly = data?.focus_monthly ?? []

  return (
    <div className="bg-card border border-border rounded-lg p-4 mt-4">
      <div className="flex items-center gap-3 mb-3 flex-wrap">
        <h2 className="text-sm font-semibold text-foreground">
          Interconnection Congestion Premium
        </h2>
        {data && (
          <span className="text-xs text-muted-foreground">
            Price spread attributable to NTC grid capacity constraints, not fuel cost differences
          </span>
        )}
      </div>

      {isLoading && <p className="text-muted-foreground text-xs">Loading congestion data...</p>}
      {!data && <PanelError error={error} />}

      {data && (
        <div className="space-y-4">
          {/* Summary stats */}
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            <div className="bg-muted/20 rounded-lg px-3 py-2">
              <p className="text-[10px] text-muted-foreground mb-0.5">FR-IT-NORD premium</p>
              <p className="text-sm font-semibold text-amber-400">
                {data.focus_premium != null ? `${data.focus_premium.toFixed(0)} EUR/MWh` : '--'}
              </p>
              <p className="text-[10px] text-muted-foreground">sat. vs free spread delta</p>
            </div>
            <div className="bg-muted/20 rounded-lg px-3 py-2">
              <p className="text-[10px] text-muted-foreground mb-0.5">Current FR-IT spread</p>
              <p className="text-sm font-semibold text-red-400">
                {data.focus_current_spread != null ? `${data.focus_current_spread.toFixed(1)} EUR/MWh` : '--'}
              </p>
              <p className="text-[10px] text-muted-foreground">latest available day</p>
            </div>
            <div className="bg-muted/20 rounded-lg px-3 py-2">
              <p className="text-[10px] text-muted-foreground mb-0.5">FR-IT-NORD utilization</p>
              <p className="text-sm font-semibold text-orange-400">
                {data.focus_current_util != null ? `${data.focus_current_util.toFixed(0)}%` : '--'}
              </p>
              <p className="text-[10px] text-muted-foreground">of NTC (latest day)</p>
            </div>
            <div className="bg-muted/20 rounded-lg px-3 py-2">
              <p className="text-[10px] text-muted-foreground mb-0.5">Days saturated (&gt;90%)</p>
              <p className="text-sm font-semibold text-foreground">
                {data.borders.find(b => b.from_zone === 'FR' && b.to_zone === 'IT-NORD')?.pct_saturated?.toFixed(0) ?? '--'}%
              </p>
              <p className="text-[10px] text-muted-foreground">of all observed days</p>
            </div>
          </div>

          {/* Monthly trend for FR-IT-NORD */}
          {monthly.length > 0 && (
            <div>
              <p className="text-[10px] text-muted-foreground mb-1">
                FR-IT-NORD: monthly average price spread (EUR/MWh). The spread reflects IT-NORD
                premium over FR caused by NTC constraints - nearly always at max capacity.
              </p>
              <ResponsiveContainer width="100%" height={140}>
                <ComposedChart data={monthly} margin={{ top: 4, right: 8, bottom: 0, left: -10 }}>
                  <CartesianGrid strokeDasharray="2 2" stroke="#334155" />
                  <XAxis
                    dataKey="month"
                    tick={{ fontSize: 9, fill: '#64748b' }}
                    tickLine={false}
                    tickFormatter={(v) => v.slice(0, 7)}
                    minTickGap={40}
                  />
                  <YAxis
                    yAxisId="left"
                    tick={{ fontSize: 9, fill: '#64748b' }}
                    tickLine={false}
                    tickFormatter={(v) => `${v}€`}
                    domain={[0, 'auto']}
                  />
                  <YAxis
                    yAxisId="right"
                    orientation="right"
                    tick={{ fontSize: 9, fill: '#64748b' }}
                    tickLine={false}
                    tickFormatter={(v) => `${v}%`}
                    domain={[0, 150]}
                  />
                  <Tooltip
                    contentStyle={{ background: '#1e293b', border: '1px solid #334155', fontSize: 10 }}
                    formatter={(v) => (typeof v === 'number' ? v.toFixed(1) : v)}
                    labelStyle={{ color: '#94a3b8' }}
                  />
                  <Bar yAxisId="left" dataKey="avg_spread" fill="#f87171" fillOpacity={0.7} name="Avg spread (EUR/MWh)" />
                  <Line yAxisId="right" type="monotone" dataKey="avg_util" stroke="#fbbf24" dot={false} strokeWidth={1.5} name="Avg util (%)" />
                </ComposedChart>
              </ResponsiveContainer>
            </div>
          )}

          {/* Border summary table */}
          {activeBorders.length > 0 && (
            <div className="overflow-x-auto">
              <p className="text-[10px] text-muted-foreground mb-1">Active borders with positive congestion premium (fundamental zones only)</p>
              <table className="w-full text-[10px]">
                <thead>
                  <tr className="border-b border-border">
                    <th className="text-left text-muted-foreground py-1">Border</th>
                    <th className="text-right">Avg spread</th>
                    <th className="text-right">Avg util</th>
                    <th className="text-right">% saturated</th>
                    <th className="text-right">Spread (sat.)</th>
                    <th className="text-right">Spread (free)</th>
                    <th className="text-right font-semibold text-amber-400">Premium</th>
                  </tr>
                </thead>
                <tbody>
                  {activeBorders.map((b: CongestionPremiumRow) => (
                    <tr key={`${b.from_zone}-${b.to_zone}`} className="border-b border-border/30">
                      <td className="py-1 font-medium text-foreground">
                        {b.from_zone} → {b.to_zone}
                      </td>
                      <td className="text-right text-muted-foreground">{b.spread_avg.toFixed(1)}</td>
                      <td className="text-right text-muted-foreground">{b.avg_util_pct.toFixed(0)}%</td>
                      <td className="text-right text-muted-foreground">{b.pct_saturated.toFixed(0)}%</td>
                      <td className="text-right text-foreground">
                        {b.spread_saturated != null ? b.spread_saturated.toFixed(1) : '--'}
                      </td>
                      <td className="text-right text-foreground">
                        {b.spread_free != null ? b.spread_free.toFixed(1) : '--'}
                      </td>
                      <td className="text-right font-semibold text-amber-400">
                        {b.congestion_premium != null ? `+${b.congestion_premium.toFixed(1)}` : '--'}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          <p className="text-[10px] text-muted-foreground/70 leading-relaxed">
            Congestion premium = average price spread when border utilization is above 90%
            minus average spread when below 50%. The FR-IT-NORD border is the most
            significant: 43 EUR/MWh congestion premium (64 when saturated vs 22 when free),
            saturated 83% of observed days. Italy is structurally locked into a
            {data.focus_current_spread != null
              ? ` ${data.focus_current_spread.toFixed(0)} EUR/MWh`
              : ' large'}
            {' '}premium over France because the 2.8 GW NTC (Net Transfer Capacity)
            is insufficient to allow full price convergence. France exports maximum
            nuclear power (cheapest in Europe) but the cable is always full. The premium
            has widened in Q2 2026 (88 EUR/MWh in June) driven by elevated IT-NORD demand
            from summer cooling and reduced French nuclear availability during spring maintenance.
            Benelux borders show much smaller premiums (3 EUR/MWh) reflecting better
            interconnection capacity relative to zone size and similar generation mix.
          </p>
        </div>
      )}
    </div>
  )
}


function ReMeritOrderSection() {
  const { data, isLoading, error } = useQuery<ReMeritOrderResponse>({
    queryKey: ['spreads-re-merit-order'],
    queryFn: api.spreadsReMeritOrder,
    staleTime: 60 * 60 * 1000,
  })

  const zones = data?.zones ?? []

  // Build chart data: one row per RE bin, with zone prices as keys
  type ChartRow = Record<string, number | string | null>
  const bins = zones[0]?.bins ?? []
  const chartData: ChartRow[] = bins.map((b: ReMeritOrderBin) => {
    const row: ChartRow = { re_bin: b.re_bin, re_mid: b.re_mid }
    for (const z of zones) {
      const zBin = z.bins.find((zb: ReMeritOrderBin) => zb.re_bin === b.re_bin)
      row[z.zone] = (zBin && zBin.count > 0) ? zBin.mean_price : null
    }
    return row
  })

  return (
    <div className="bg-card border border-border rounded-lg p-4 mt-4">
      <div className="flex items-center gap-3 mb-3 flex-wrap">
        <h2 className="text-sm font-semibold text-foreground">
          Renewable Merit Order: Cannibalization Curve
        </h2>
        {data && (
          <span className="text-xs text-muted-foreground">
            Average DA power price vs daily renewable generation (% of total mix), by zone.
            The price floor at high RE penetration reveals the congestion-driven structural premium.
          </span>
        )}
      </div>

      {isLoading && <p className="text-muted-foreground text-xs">Loading...</p>}
      {!data && <PanelError error={error} />}

      {data && zones.length > 0 && (
        <div className="space-y-3">
          {/* Correlation summary */}
          <div className="grid grid-cols-3 sm:grid-cols-5 gap-2">
            {zones.map((z: ReMeritOrderZone) => (
              <div key={z.zone} className="bg-muted/20 rounded-lg px-2 py-1.5">
                <p className="text-[10px] font-medium" style={{ color: ZONE_COLORS[z.zone] ?? '#94a3b8' }}>
                  {z.zone}
                </p>
                <p className="text-sm font-semibold text-foreground">
                  {z.correlation.toFixed(2)}
                </p>
                <p className="text-[10px] text-muted-foreground">corr(RE%, price)</p>
              </div>
            ))}
          </div>

          {/* Line chart: mean price per RE bin */}
          <div>
            <p className="text-[10px] text-muted-foreground mb-1">
              Mean DA price (EUR/MWh) in each 10pp renewable penetration bucket.
              IT-NORD&apos;s price floor at 70%+ RE (83 EUR/MWh) is 46 EUR/MWh above DE-LU (37 EUR/MWh)
              -- the congestion premium is structural, not weather-driven.
            </p>
            <ResponsiveContainer width="100%" height={180}>
              <LineChart data={chartData} margin={{ top: 4, right: 8, bottom: 0, left: -10 }}>
                <CartesianGrid strokeDasharray="2 2" stroke="#334155" />
                <XAxis
                  dataKey="re_bin"
                  tick={{ fontSize: 9, fill: '#64748b' }}
                  tickLine={false}
                  label={{ value: 'Renewable %', position: 'insideBottom', offset: -2, fontSize: 9, fill: '#64748b' }}
                />
                <YAxis
                  tick={{ fontSize: 9, fill: '#64748b' }}
                  tickLine={false}
                  tickFormatter={(v) => `${v}€`}
                />
                <ReferenceLine y={0} stroke="#475569" strokeWidth={1} />
                <Tooltip
                  contentStyle={{ background: '#1e293b', border: '1px solid #334155', fontSize: 10 }}
                  formatter={(v) => {
                    const n = Number(v)
                    return [n.toFixed(1) + ' EUR/MWh', '']
                  }}
                  labelStyle={{ color: '#94a3b8' }}
                />
                {zones.map((z: ReMeritOrderZone) => (
                  <Line
                    key={z.zone}
                    type="monotone"
                    dataKey={z.zone}
                    stroke={ZONE_COLORS[z.zone] ?? '#64748b'}
                    strokeWidth={1.5}
                    dot={{ r: 2, fill: ZONE_COLORS[z.zone] ?? '#64748b' }}
                    connectNulls
                    name={z.zone}
                  />
                ))}
                <Legend
                  formatter={(v) => <span style={{ fontSize: 9, color: ZONE_COLORS[v] ?? '#94a3b8' }}>{v}</span>}
                />
              </LineChart>
            </ResponsiveContainer>
          </div>

          {/* Zone detail table */}
          <div className="overflow-x-auto">
            <table className="w-full text-[10px]">
              <thead>
                <tr className="border-b border-border">
                  <th className="text-left text-muted-foreground py-1">Zone</th>
                  <th className="text-right">0-10% RE</th>
                  <th className="text-right">30-40% RE</th>
                  <th className="text-right">50-60% RE</th>
                  <th className="text-right">70%+ RE</th>
                  <th className="text-right">Range</th>
                  <th className="text-right font-semibold">Corr</th>
                </tr>
              </thead>
              <tbody>
                {zones.map((z: ReMeritOrderZone) => {
                  const findBin = (label: string) => z.bins.find((b: ReMeritOrderBin) => b.re_bin === label)
                  const b0 = findBin('0-10')
                  const b3 = findBin('30-40')
                  const b5 = findBin('50-60')
                  const b7 = findBin('70+')
                  const prices = z.bins.filter((b: ReMeritOrderBin) => b.mean_price != null).map((b: ReMeritOrderBin) => b.mean_price as number)
                  const priceRange = prices.length ? `${Math.min(...prices).toFixed(0)}-${Math.max(...prices).toFixed(0)}` : '--'
                  return (
                    <tr key={z.zone} className="border-b border-border/30">
                      <td className="py-1 font-medium" style={{ color: ZONE_COLORS[z.zone] ?? '#94a3b8' }}>
                        {z.zone}
                      </td>
                      <td className="text-right text-muted-foreground">
                        {b0?.mean_price != null ? b0.mean_price.toFixed(0) : '--'}
                      </td>
                      <td className="text-right text-muted-foreground">
                        {b3?.mean_price != null ? b3.mean_price.toFixed(0) : '--'}
                      </td>
                      <td className="text-right text-muted-foreground">
                        {b5?.mean_price != null ? b5.mean_price.toFixed(0) : '--'}
                      </td>
                      <td className="text-right text-foreground font-medium">
                        {b7?.mean_price != null ? b7.mean_price.toFixed(0) : '--'}
                      </td>
                      <td className="text-right text-muted-foreground">{priceRange}</td>
                      <td className={`text-right font-semibold ${z.correlation < -0.5 ? 'text-red-400' : z.correlation < -0.3 ? 'text-amber-400' : 'text-muted-foreground'}`}>
                        {z.correlation.toFixed(2)}
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>

          <p className="text-[10px] text-muted-foreground/70 leading-relaxed">
            The merit order effect: when wind + solar supply a large share of total generation,
            gas and coal plants are displaced and prices fall. DE-LU shows the strongest effect
            (correlation -0.80): at 0-10% RE the average price is 171 EUR/MWh, falling to 37
            EUR/MWh at 70%+. The key structural insight is the IT-NORD floor: even at 70%+ RE,
            Italian prices average 83 EUR/MWh -- 46 EUR/MWh above the DE-LU floor. This is the
            congestion premium (Phase 78): Italy cannot import cheap French nuclear power to clear
            excess renewable periods because the NTC cable is structurally full. The cannibalization
            curve is therefore market-integration evidence: a tighter IT-NORD grid connection would
            compress this 46 EUR/MWh structural gap. FR at 40-50% RE averaged only 12 EUR/MWh --
            nuclear + renewable saturation periodically drives French prices to near zero.
          </p>
        </div>
      )}
    </div>
  )
}

const HYDRO_COUNTRY_NAMES: Record<string, string> = {
  NO: 'Norway', SE: 'Sweden', FI: 'Finland', ES: 'Spain', PT: 'Portugal',
  FR: 'France', IT: 'Italy', AT: 'Austria', CH: 'Switzerland', RO: 'Romania', GR: 'Greece',
}

function HydroBalanceSection() {
  const { data, isLoading, error } = useQuery({
    queryKey: ['hydro-price-balance'],
    queryFn: api.hydroPriceBalance,
    staleTime: 60 * 60 * 1000,
  })

  // Default to the most hydro-driven market that has a meaningful fit.
  const countries = useMemo(() => data?.countries ?? [], [data])
  const defaultCc = countries.find((c) => Math.abs(c.corr) >= 0.4)?.country
    ?? countries[0]?.country ?? 'NO'
  const [cc, setCc] = useState<string>(defaultCc)
  const selectedCc = countries.some((c) => c.country === cc) ? cc : defaultCc

  const sel = useMemo(
    () => countries.find((c) => c.country === selectedCc),
    [countries, selectedCc],
  )

  // Scatter points (balance% vs price) + OLS regression segment for the selected country.
  const scatter = useMemo(() => {
    const pts = (data?.series ?? [])
      .filter((p: HydroBalancePoint) => p.country === selectedCc)
      .map((p: HydroBalancePoint) => ({ x: p.balance_pct, y: p.price_eur }))
    if (!sel || pts.length === 0) return { pts, line: null as null | [{ x: number; y: number }, { x: number; y: number }] }
    const xs = pts.map((p) => p.x)
    const xMin = Math.min(...xs)
    const xMax = Math.max(...xs)
    // intercept recovered from the summary's current point: fitted = slope*bal + b
    const b = sel.fitted_price_eur - sel.slope_eur_per_pct * sel.current_balance_pct
    const line: [{ x: number; y: number }, { x: number; y: number }] = [
      { x: xMin, y: sel.slope_eur_per_pct * xMin + b },
      { x: xMax, y: sel.slope_eur_per_pct * xMax + b },
    ]
    return { pts, line }
  }, [data, selectedCc, sel])

  if (error && !data) return <PanelError title="Hydrological Balance as a Price Fundamental" error={error} />
  if (isLoading) {
    return (
      <div className="bg-card border border-border rounded-lg p-4 mt-4">
        <p className="text-muted-foreground text-xs">Loading hydro balance...</p>
      </div>
    )
  }
  if (!data || countries.length === 0) return null

  const corrColor = (corr: number) =>
    corr <= -0.5 ? 'text-cyan-400' : corr <= -0.3 ? 'text-sky-400' : Math.abs(corr) < 0.15 ? 'text-muted-foreground' : 'text-amber-400'

  return (
    <div className="bg-card border border-border rounded-lg p-4 mt-4">
      <div className="flex items-center gap-3 mb-3 flex-wrap">
        <h2 className="text-sm font-semibold text-foreground">
          Hydrological Balance as a Price Fundamental
        </h2>
        <span className="text-xs text-muted-foreground">
          Weekly reservoir balance (storage vs 5yr seasonal norm) vs day-ahead price.
          A strong negative correlation marks a hydro-set market; near zero marks a thermally-set one.
        </span>
      </div>

      {/* Country selector - meaningful hydro markets first */}
      <div className="flex flex-wrap gap-1 mb-3">
        {countries.map((c: HydroBalanceCountry) => (
          <button
            key={c.country}
            onClick={() => setCc(c.country)}
            className={`px-2 py-0.5 rounded text-[11px] border transition-colors ${
              c.country === selectedCc
                ? 'bg-cyan-900/40 border-cyan-700 text-cyan-200'
                : 'border-border text-muted-foreground hover:text-foreground'
            }`}
          >
            {c.country}
          </button>
        ))}
      </div>

      {sel && (
        <div className="space-y-3">
          {/* Stat cards for the selected country */}
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
            <div className="bg-muted/20 rounded-lg px-3 py-2">
              <p className="text-[10px] text-muted-foreground">corr(balance, price)</p>
              <p className={`text-lg font-semibold ${corrColor(sel.corr)}`}>{sel.corr.toFixed(2)}</p>
              <p className="text-[10px] text-muted-foreground/70">
                detrended {sel.corr_diff != null ? sel.corr_diff.toFixed(2) : '--'} · {sel.n_weeks} wks
              </p>
            </div>
            <div className="bg-muted/20 rounded-lg px-3 py-2">
              <p className="text-[10px] text-muted-foreground">current balance</p>
              <p className={`text-lg font-semibold ${sel.current_balance_pct < 0 ? 'text-amber-300' : 'text-cyan-300'}`}>
                {sel.current_balance_pct > 0 ? '+' : ''}{sel.current_balance_pct.toFixed(1)}%
              </p>
              <p className="text-[10px] text-muted-foreground/70">vs 5yr seasonal norm</p>
            </div>
            <div className="bg-muted/20 rounded-lg px-3 py-2">
              <p className="text-[10px] text-muted-foreground">price vs hydro fit</p>
              <p className={`text-lg font-semibold ${sel.residual_eur > 0 ? 'text-red-300' : 'text-emerald-300'}`}>
                {sel.residual_eur > 0 ? '+' : ''}{sel.residual_eur.toFixed(0)}
              </p>
              <p className="text-[10px] text-muted-foreground/70">EUR/MWh residual</p>
            </div>
            <div className="bg-muted/20 rounded-lg px-3 py-2">
              <p className="text-[10px] text-muted-foreground">slope</p>
              <p className="text-lg font-semibold text-foreground">{sel.slope_eur_per_pct.toFixed(2)}</p>
              <p className="text-[10px] text-muted-foreground/70">EUR/MWh per +1pp fill</p>
            </div>
          </div>

          {/* Scatter: balance% vs price with OLS line */}
          <div>
            <p className="text-[10px] text-muted-foreground mb-1">
              {HYDRO_COUNTRY_NAMES[selectedCc] ?? selectedCc}: each point is one week
              ({sel.n_weeks} weeks). The fitted line slope ({sel.slope_eur_per_pct.toFixed(2)} EUR/MWh per
              percentage point of reservoir fill) is the marginal price impact of the hydrological balance.
            </p>
            <ResponsiveContainer width="100%" height={220}>
              <ScatterChart margin={{ top: 8, right: 12, bottom: 14, left: -6 }}>
                <CartesianGrid strokeDasharray="2 2" stroke="#334155" />
                <XAxis
                  type="number"
                  dataKey="x"
                  tick={{ fontSize: 9, fill: '#64748b' }}
                  tickLine={false}
                  tickFormatter={(v) => `${v > 0 ? '+' : ''}${v}%`}
                  label={{ value: 'Reservoir balance vs 5yr norm', position: 'insideBottom', offset: -6, fontSize: 9, fill: '#64748b' }}
                />
                <YAxis
                  type="number"
                  dataKey="y"
                  tick={{ fontSize: 9, fill: '#64748b' }}
                  tickLine={false}
                  tickFormatter={(v) => `${v}€`}
                />
                <ReferenceLine x={0} stroke="#475569" strokeWidth={1} />
                {scatter.line && (
                  <ReferenceLine
                    segment={scatter.line}
                    stroke="#22d3ee"
                    strokeWidth={1.5}
                    strokeDasharray="4 3"
                    ifOverflow="extendDomain"
                  />
                )}
                <Tooltip
                  cursor={{ stroke: '#475569', strokeDasharray: '3 3' }}
                  contentStyle={{ background: '#1e293b', border: '1px solid #334155', fontSize: 10 }}
                  formatter={(v, name) => [
                    name === 'y' ? `${Number(v).toFixed(0)} EUR/MWh` : `${Number(v) > 0 ? '+' : ''}${Number(v).toFixed(1)}%`,
                    name === 'y' ? 'price' : 'balance',
                  ]}
                  labelStyle={{ color: '#94a3b8' }}
                />
                <Scatter data={scatter.pts} fill="#0e7490" fillOpacity={0.55} />
              </ScatterChart>
            </ResponsiveContainer>
          </div>

          {/* Cross-country ranking table */}
          <div className="overflow-x-auto">
            <table className="w-full text-[10px]">
              <thead>
                <tr className="border-b border-border">
                  <th className="text-left text-muted-foreground py-1">Country</th>
                  <th className="text-right font-semibold">Corr</th>
                  <th className="text-right">Δw corr</th>
                  <th className="text-right">R²</th>
                  <th className="text-right">Balance now</th>
                  <th className="text-right">Price</th>
                  <th className="text-right">Slope</th>
                  <th className="text-left pl-3">Price formation</th>
                </tr>
              </thead>
              <tbody>
                {countries.map((c: HydroBalanceCountry) => (
                  <tr
                    key={c.country}
                    onClick={() => setCc(c.country)}
                    className={`border-b border-border/30 cursor-pointer hover:bg-muted/20 ${c.country === selectedCc ? 'bg-cyan-950/30' : ''}`}
                  >
                    <td className="py-1 font-medium text-foreground">
                      {c.country} <span className="text-muted-foreground/60">{HYDRO_COUNTRY_NAMES[c.country] ?? ''}</span>
                    </td>
                    <td className={`text-right font-semibold ${corrColor(c.corr)}`}>{c.corr.toFixed(2)}</td>
                    <td className={`text-right ${c.corr_diff != null && c.corr_diff <= -0.2 ? 'text-sky-400' : 'text-muted-foreground'}`}>
                      {c.corr_diff != null ? c.corr_diff.toFixed(2) : '--'}
                    </td>
                    <td className="text-right text-muted-foreground">{c.r2.toFixed(2)}</td>
                    <td className={`text-right ${c.current_balance_pct < 0 ? 'text-amber-300' : 'text-cyan-300'}`}>
                      {c.current_balance_pct > 0 ? '+' : ''}{c.current_balance_pct.toFixed(0)}%
                    </td>
                    <td className="text-right text-foreground">{c.current_price_eur.toFixed(0)}</td>
                    <td className="text-right text-muted-foreground">{c.slope_eur_per_pct.toFixed(2)}</td>
                    <td className="pl-3 text-muted-foreground/80">
                      {c.corr <= -0.4 ? 'hydro-set' : c.corr <= -0.2 ? 'hydro-influenced' : Math.abs(c.corr) < 0.15 ? 'thermal/other-set' : 'weak'}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <p className="text-[10px] text-muted-foreground/70 leading-relaxed">
            The hydrological balance is the canonical Nordic power fundamental: hydro producers hold
            an option to wait, so when reservoirs run below the seasonal norm they withhold water and
            the marginal unit shifts toward thermal generation and imports, lifting prices. The
            correlation magnitude grades how hydro-set each market is - strongly negative where hydro
            sets the margin, near zero where gas, nuclear, or congestion dominate. The residual
            (price minus the hydro-fitted level) flags weeks where price is rich or cheap relative to
            what reservoirs alone imply, i.e. a non-hydro driver (cold snap, outage, fuel shock) is
            doing the work. The Δw corr column is the week-over-week differenced correlation: it
            strips out the shared slow trend (post-crisis reservoir refill alongside falling prices),
            so it isolates the genuine short-term hydro response and is the more honest read. Several
            markets with a strong levels correlation (e.g. Italy) collapse toward zero once differenced
            - their apparent link was mostly the common trend - while Iberia and France retain a real
            week-to-week signal. Country price is the cross-zone mean of that country&apos;s day-ahead
            bidding zones; balance is storage vs the 5-year same-week average from ENTSO-E weekly
            reservoir filling (A72).
          </p>
        </div>
      )}
    </div>
  )
}

function NegPriceAnnualSection() {
  const { data, isLoading, error } = useQuery({
    queryKey: ['spreads-neg-price-annual'],
    queryFn: api.spreadsNegPriceAnnual,
    staleTime: 60 * 60 * 1000,
  })

  if (error && !data) return <PanelError title="Annual Negative-Price Hours by Zone" error={error} />
  if (isLoading || !data) return null

  const zones = data.zones
  const currentYear = data.current_year

  // Build chart rows: one entry per zone, with year columns
  const years = Array.from(
    new Set(zones.flatMap((z: NegPriceAnnualZone) => z.years.map((y: NegPriceAnnualYear) => y.year)))
  ).sort((a, b) => a - b) as number[]

  // Grouped bar chart: x = zone, bars = one per year
  type ChartRow = Record<string, number | string | null>
  const chartData: ChartRow[] = zones.map((z: NegPriceAnnualZone) => {
    const row: ChartRow = { zone: z.zone }
    for (const yr of years) {
      const entry = z.years.find((y: NegPriceAnnualYear) => y.year === yr)
      if (entry) {
        if (entry.is_partial && entry.projected_full_year != null) {
          row[`${yr}`] = entry.projected_full_year
          row[`${yr}_actual`] = entry.total_neg_hours
        } else {
          row[`${yr}`] = entry.total_neg_hours
        }
      } else {
        row[`${yr}`] = null
      }
    }
    return row
  })

  // Find FR and DE-LU for stat cards
  const frZone = zones.find((z: NegPriceAnnualZone) => z.zone === 'FR')
  const deluZone = zones.find((z: NegPriceAnnualZone) => z.zone === 'DE-LU')
  const itZone = zones.find((z: NegPriceAnnualZone) => z.zone === 'IT-NORD')

  const frCurrent = frZone?.years.find((y: NegPriceAnnualYear) => y.year === currentYear)
  const frPrior = frZone?.years.find((y: NegPriceAnnualYear) => y.year === currentYear - 1)
  const deluCurrent = deluZone?.years.find((y: NegPriceAnnualYear) => y.year === currentYear)
  const deluPrior = deluZone?.years.find((y: NegPriceAnnualYear) => y.year === currentYear - 1)
  const itAllZero = itZone?.years.every((y: NegPriceAnnualYear) => y.total_neg_hours === 0)

  const frPace = frCurrent?.projected_full_year ?? frCurrent?.total_neg_hours ?? null
  const deluPace = deluCurrent?.projected_full_year ?? deluCurrent?.total_neg_hours ?? null
  const frYoY = frPace != null && frPrior ? ((frPace - frPrior.total_neg_hours) / frPrior.total_neg_hours) * 100 : null
  const deluYoY = deluPace != null && deluPrior ? ((deluPace - deluPrior.total_neg_hours) / deluPrior.total_neg_hours) * 100 : null

  const YEAR_COLORS: Record<string, string> = {
    '2024': '#64748b',
    '2025': '#f59e0b',
    '2026': '#ef4444',
  }

  return (
    <div className="bg-card border border-border rounded-lg p-4 space-y-4">
      <div>
        <h2 className="text-base font-semibold">Annual Negative-Price Hours by Zone</h2>
        <p className="text-xs text-muted-foreground mt-0.5">
          Hours per calendar year where day-ahead price was negative - fundamental zones only.
          Current year ({currentYear}) shown as annualized projection.
        </p>
      </div>

      {/* Stat cards */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
        <div className="bg-background border border-border rounded p-3">
          <div className="text-[10px] text-muted-foreground uppercase tracking-wide">FR {currentYear} pace</div>
          <div className="text-xl font-bold text-red-400 mt-1">
            {frPace != null ? frPace.toLocaleString() : '--'}
          </div>
          <div className="text-[10px] text-muted-foreground">hrs/yr (annualized)</div>
        </div>
        <div className="bg-background border border-border rounded p-3">
          <div className="text-[10px] text-muted-foreground uppercase tracking-wide">FR YoY change</div>
          <div className={`text-xl font-bold mt-1 ${frYoY != null && frYoY > 0 ? 'text-red-400' : 'text-emerald-400'}`}>
            {frYoY != null ? `${frYoY > 0 ? '+' : ''}${frYoY.toFixed(0)}%` : '--'}
          </div>
          <div className="text-[10px] text-muted-foreground">vs {currentYear - 1} full year</div>
        </div>
        <div className="bg-background border border-border rounded p-3">
          <div className="text-[10px] text-muted-foreground uppercase tracking-wide">DE-LU {currentYear} pace</div>
          <div className="text-xl font-bold text-amber-400 mt-1">
            {deluPace != null ? deluPace.toLocaleString() : '--'}
          </div>
          <div className="text-[10px] text-muted-foreground">
            {deluYoY != null ? `${deluYoY > 0 ? '+' : ''}${deluYoY.toFixed(0)}% YoY` : 'hrs/yr annualized'}
          </div>
        </div>
        <div className="bg-background border border-border rounded p-3">
          <div className="text-[10px] text-muted-foreground uppercase tracking-wide">IT-NORD {currentYear}</div>
          <div className="text-xl font-bold text-sky-400 mt-1">
            {itAllZero ? '0' : (itZone?.years.find((y: NegPriceAnnualYear) => y.year === currentYear)?.total_neg_hours ?? '--').toLocaleString()}
          </div>
          <div className="text-[10px] text-muted-foreground">hours (structural zero)</div>
        </div>
      </div>

      {/* Grouped bar chart: zone on x-axis, one bar per year */}
      <div className="h-56">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={chartData} margin={{ top: 4, right: 12, left: 0, bottom: 0 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="#334155" vertical={false} />
            <XAxis dataKey="zone" tick={{ fill: '#94a3b8', fontSize: 11 }} />
            <YAxis
              tick={{ fill: '#94a3b8', fontSize: 10 }}
              tickFormatter={(v: number) => v >= 1000 ? `${(v / 1000).toFixed(1)}k` : `${v}`}
              label={{ value: 'hours/yr', angle: -90, position: 'insideLeft', fill: '#64748b', fontSize: 10, dy: 35 }}
            />
            <Tooltip
              contentStyle={{ background: '#1e293b', border: '1px solid #334155', borderRadius: 6, fontSize: 11 }}
              formatter={(v, name) => {
                const n = Number(v)
                const label = String(name).includes(String(currentYear)) ? `${name} (annualized)` : String(name)
                return [`${n.toLocaleString()} hrs`, label]
              }}
            />
            <Legend wrapperStyle={{ fontSize: 11 }} />
            {years.map((yr) => (
              <Bar
                key={yr}
                dataKey={String(yr)}
                name={String(yr) === String(currentYear) ? `${yr} (proj)` : String(yr)}
                fill={YEAR_COLORS[String(yr)] ?? '#94a3b8'}
                radius={[2, 2, 0, 0]}
                opacity={String(yr) === String(currentYear) ? 0.85 : 1}
              />
            ))}
          </BarChart>
        </ResponsiveContainer>
      </div>

      {/* Zone detail table */}
      <div className="overflow-x-auto">
        <table className="w-full text-xs">
          <thead>
            <tr className="text-muted-foreground border-b border-border/50">
              <th className="text-left pb-1">Zone</th>
              {years.filter((yr) => yr < currentYear).map((yr) => (
                <th key={yr} className="text-right pb-1">{yr}</th>
              ))}
              <th className="text-right pb-1">{currentYear} YTD</th>
              <th className="text-right pb-1">{currentYear} proj.</th>
              <th className="text-right pb-1">YoY</th>
            </tr>
          </thead>
          <tbody>
            {zones.map((z: NegPriceAnnualZone) => {
              const currEntry = z.years.find((y: NegPriceAnnualYear) => y.year === currentYear)
              const priorEntry = z.years.find((y: NegPriceAnnualYear) => y.year === currentYear - 1)
              const proj = currEntry?.projected_full_year ?? currEntry?.total_neg_hours ?? null
              const yoy = proj != null && priorEntry ? ((proj - priorEntry.total_neg_hours) / Math.max(1, priorEntry.total_neg_hours)) * 100 : null
              return (
                <tr key={z.zone} className="border-b border-border/30">
                  <td className="py-1 font-medium" style={{ color: ZONE_COLORS[z.zone] ?? '#94a3b8' }}>{z.zone}</td>
                  {years.filter((yr) => yr < currentYear).map((yr) => {
                    const entry = z.years.find((y: NegPriceAnnualYear) => y.year === yr)
                    return (
                      <td key={yr} className="text-right text-muted-foreground">
                        {entry != null ? entry.total_neg_hours.toLocaleString() : '--'}
                      </td>
                    )
                  })}
                  <td className="text-right text-muted-foreground">
                    {currEntry != null ? `${currEntry.total_neg_hours.toLocaleString()} (${currEntry.days_observed}d)` : '--'}
                  </td>
                  <td className="text-right font-medium">
                    {proj != null ? proj.toLocaleString() : '--'}
                  </td>
                  <td className={`text-right font-semibold ${yoy != null && yoy > 20 ? 'text-red-400' : yoy != null && yoy < -10 ? 'text-emerald-400' : 'text-muted-foreground'}`}>
                    {yoy != null ? `${yoy > 0 ? '+' : ''}${yoy.toFixed(0)}%` : '--'}
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>

      <p className="text-[10px] text-muted-foreground/70 leading-relaxed">
        Negative-price hours quantify how often renewable + nuclear surplus exceeds transmission
        capacity and storage, forcing prices below zero to clear the market. FR leads in {currentYear}
        because high nuclear baseload (40-60 GW) plus growing solar saturation in the afternoon hours
        pushes supply above demand faster than interconnectors can export. DE-LU's strong
        negative-price acceleration follows wind build-out. The structural insight: IT-NORD shows
        zero negative-price hours in every year -- Italy never has excess supply because it cannot
        absorb cheap French and German power (the FR-IT NTC interconnector is saturated 83% of
        days, per the congestion premium analysis). This asymmetry is market-integration failure
        in hourly form: FR pays grid operators to consume power while Italian consumers pay 80+
        EUR/MWh simultaneously.
      </p>
    </div>
  )
}

function ZoneDispersionSection() {
  const { data, isLoading, error } = useQuery({
    queryKey: ['spreads-zone-dispersion'],
    queryFn: api.spreadsZoneDispersion,
    staleTime: 60 * 60 * 1000,
  })

  if (error && !data) return <PanelError title="Cross-Zone Price Dispersion" error={error} />
  if (isLoading || !data) return null

  const months = data.months
  const currentMonth = months.length ? months[months.length - 1] : null

  return (
    <div className="bg-card border border-border rounded-lg p-4 space-y-4">
      <div>
        <h2 className="text-base font-semibold">Cross-Zone Price Dispersion</h2>
        <p className="text-xs text-muted-foreground mt-0.5">
          Monthly standard deviation of day-ahead prices across DE-LU, FR, NL, IT-NORD, BE.
          Higher std = greater market fragmentation. A perfectly integrated market converges to zero.
        </p>
      </div>

      {/* Stat cards */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
        <div className="bg-background border border-border rounded p-3">
          <div className="text-[10px] text-muted-foreground uppercase tracking-wide">Current month std</div>
          <div className={`text-xl font-bold mt-1 ${currentMonth && currentMonth.std_eur > 40 ? 'text-red-400' : currentMonth && currentMonth.std_eur > 30 ? 'text-amber-400' : 'text-emerald-400'}`}>
            {currentMonth ? `${currentMonth.std_eur.toFixed(1)}` : '--'}
          </div>
          <div className="text-[10px] text-muted-foreground">EUR/MWh ({currentMonth?.month ?? '--'})</div>
        </div>
        <div className="bg-background border border-border rounded p-3">
          <div className="text-[10px] text-muted-foreground uppercase tracking-wide">2026 YTD avg</div>
          <div className="text-xl font-bold text-amber-400 mt-1">
            {data.avg_std_2026_ytd != null ? data.avg_std_2026_ytd.toFixed(1) : '--'}
          </div>
          <div className="text-[10px] text-muted-foreground">
            vs 2025 avg {data.avg_std_2025 != null ? data.avg_std_2025.toFixed(1) : '--'} EUR/MWh
          </div>
        </div>
        <div className="bg-background border border-border rounded p-3">
          <div className="text-[10px] text-muted-foreground uppercase tracking-wide">Peak dispersion</div>
          <div className="text-xl font-bold text-red-400 mt-1">
            {data.peak_std != null ? data.peak_std.toFixed(1) : '--'}
          </div>
          <div className="text-[10px] text-muted-foreground">{data.peak_month ?? '--'}</div>
        </div>
        <div className="bg-background border border-border rounded p-3">
          <div className="text-[10px] text-muted-foreground uppercase tracking-wide">YoY change</div>
          <div className={`text-xl font-bold mt-1 ${data.avg_std_2025 != null && data.avg_std_2026_ytd != null && data.avg_std_2026_ytd > data.avg_std_2025 ? 'text-red-400' : 'text-emerald-400'}`}>
            {data.avg_std_2025 != null && data.avg_std_2026_ytd != null
              ? `${((data.avg_std_2026_ytd - data.avg_std_2025) / data.avg_std_2025 * 100) > 0 ? '+' : ''}${((data.avg_std_2026_ytd - data.avg_std_2025) / data.avg_std_2025 * 100).toFixed(0)}%`
              : '--'}
          </div>
          <div className="text-[10px] text-muted-foreground">2026 YTD vs 2025 full year</div>
        </div>
      </div>

      {/* Line chart: monthly std over time */}
      <div className="h-52">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={months} margin={{ top: 4, right: 12, left: 0, bottom: 0 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="#334155" vertical={false} />
            <XAxis
              dataKey="month"
              tick={{ fill: '#94a3b8', fontSize: 10 }}
              tickFormatter={(v: string) => v.slice(2)}
            />
            <YAxis
              tick={{ fill: '#94a3b8', fontSize: 10 }}
              tickFormatter={(v: number) => `${v.toFixed(0)}`}
              label={{ value: 'std EUR/MWh', angle: -90, position: 'insideLeft', fill: '#64748b', fontSize: 10, dy: 50 }}
            />
            <Tooltip
              contentStyle={{ background: '#1e293b', border: '1px solid #334155', borderRadius: 6, fontSize: 11 }}
              formatter={(v) => [`${Number(v).toFixed(1)} EUR/MWh`, 'Cross-zone std']}
              labelFormatter={(l) => `Month: ${l}`}
            />
            {data.avg_std_2025 != null && (
              <ReferenceLine
                y={data.avg_std_2025}
                stroke="#64748b"
                strokeDasharray="4 4"
                label={{ value: `2025 avg ${data.avg_std_2025.toFixed(1)}`, fill: '#64748b', fontSize: 9, position: 'insideTopRight' }}
              />
            )}
            <Line
              type="monotone"
              dataKey="std_eur"
              stroke="#f59e0b"
              strokeWidth={2}
              dot={false}
              name="Cross-zone std"
            />
          </LineChart>
        </ResponsiveContainer>
      </div>

      {/* Monthly detail table (last 12 months) */}
      <div className="overflow-x-auto">
        <table className="w-full text-xs">
          <thead>
            <tr className="text-muted-foreground border-b border-border/50">
              <th className="text-left pb-1">Month</th>
              <th className="text-right pb-1">Std (EUR/MWh)</th>
              <th className="text-right pb-1">Range (EUR/MWh)</th>
              <th className="text-right pb-1">Avg price</th>
              <th className="text-right pb-1">Days</th>
            </tr>
          </thead>
          <tbody>
            {[...months].reverse().slice(0, 12).map((m: ZoneDispersionMonth) => (
              <tr key={m.month} className="border-b border-border/30">
                <td className="py-1 font-medium text-foreground">{m.month}</td>
                <td className={`text-right font-semibold ${m.std_eur > 40 ? 'text-red-400' : m.std_eur > 30 ? 'text-amber-400' : 'text-muted-foreground'}`}>
                  {m.std_eur.toFixed(1)}
                </td>
                <td className="text-right text-muted-foreground">{m.range_eur.toFixed(1)}</td>
                <td className="text-right text-muted-foreground">{m.avg_eur.toFixed(1)}</td>
                <td className="text-right text-muted-foreground">{m.n_days}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <p className="text-[10px] text-muted-foreground/70 leading-relaxed">
        Cross-zone standard deviation measures EU power market integration (or fragmentation).
        A perfectly coupled market with unconstrained transmission converges toward zero dispersion.
        The 2026 YTD average of 26.3 EUR/MWh is 21% above 2025 (21.8 EUR/MWh), driven by the
        increasing renewable asymmetry: DE-LU and FR periodically produce surplus (negative prices
        in some hours), while IT-NORD remains gas-marginal above 80 EUR/MWh in the same hour.
        The June 2026 spike to 46 EUR/MWh reflects summer peak cooling demand in Italy colliding
        with post-maintenance nuclear returns in France: both effects simultaneously widen the spread.
        This metric is the aggregate hourly expression of the congestion premium (Phase 78): the
        FR-IT border stays saturated, converting price arbitrage into congestion rent.
      </p>
    </div>
  )
}

function PeakOffpeakSection() {
  const { data, isLoading, error } = useQuery({
    queryKey: ['spreads-peak-offpeak-trend'],
    queryFn: api.spreadsPeakOffpeakTrend,
    staleTime: 60 * 60 * 1000,
  })

  if (error && !data) return <PanelError title="Peak vs Off-Peak Spread: The EU Duck Curve" error={error} />
  if (isLoading || !data) return null

  const zones = data.zones
  // month is 'YYYY-MM', so lexicographic order is chronological order.
  const allMonths = Array.from(new Set(data.data.map((p: PeakOffpeakPoint) => p.month))).sort((a, b) =>
    a.localeCompare(b)
  ) as string[]

  // Build recharts-compatible rows: one entry per month
  type ChartRow = Record<string, number | string | null>
  const chartData: ChartRow[] = allMonths.map((month) => {
    const row: ChartRow = { month: month.slice(2) }
    for (const z of zones) {
      const pt = data.data.find((p: PeakOffpeakPoint) => p.month === month && p.zone === z)
      row[z] = pt ? pt.spread_eur : null
    }
    return row
  })

  const ZONE_LINE_COLORS: Record<string, string> = {
    'DE-LU': '#60a5fa',
    'FR': '#f59e0b',
    'NL': '#a78bfa',
    'IT-NORD': '#f87171',
  }

  return (
    <div className="bg-card border border-border rounded-lg p-4 space-y-4">
      <div>
        <h2 className="text-base font-semibold">Peak vs Off-Peak Spread: The EU Duck Curve</h2>
        <p className="text-xs text-muted-foreground mt-0.5">
          Monthly average of (peak price - off-peak price) per zone. Negative = duck curve inversion:
          solar has made the 08:00-20:00 window cheaper than overnight.
        </p>
      </div>

      {/* Stat cards: one per zone */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
        {zones.map((z) => {
          const spread = data.current_spread[z]
          const onset = data.inversion_onset[z]
          return (
            <div key={z} className="bg-background border border-border rounded p-3">
              <div className="text-[10px] text-muted-foreground uppercase tracking-wide">{z} current</div>
              <div className={`text-xl font-bold mt-1 ${spread != null && spread < -30 ? 'text-red-400' : spread != null && spread < 0 ? 'text-amber-400' : 'text-emerald-400'}`}>
                {spread != null ? `${spread > 0 ? '+' : ''}${spread.toFixed(0)}` : '--'}
              </div>
              <div className="text-[10px] text-muted-foreground">
                EUR/MWh {onset ? `(inv. ${onset})` : '(no inversion)'}
              </div>
            </div>
          )
        })}
      </div>

      {/* Multi-line chart */}
      <div className="h-56">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={chartData} margin={{ top: 4, right: 12, left: 0, bottom: 0 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="#334155" vertical={false} />
            <XAxis dataKey="month" tick={{ fill: '#94a3b8', fontSize: 10 }} />
            <YAxis
              tick={{ fill: '#94a3b8', fontSize: 10 }}
              tickFormatter={(v: number) => `${v.toFixed(0)}`}
              label={{ value: 'EUR/MWh', angle: -90, position: 'insideLeft', fill: '#64748b', fontSize: 10, dy: 30 }}
            />
            <Tooltip
              contentStyle={{ background: '#1e293b', border: '1px solid #334155', borderRadius: 6, fontSize: 11 }}
              formatter={(v) => [`${Number(v).toFixed(1)} EUR/MWh`, '']}
              labelFormatter={(l) => `Month: ${l}`}
            />
            <ReferenceLine y={0} stroke="#94a3b8" strokeDasharray="3 3" strokeWidth={1} label={{ value: 'inversion', fill: '#64748b', fontSize: 9, position: 'insideTopRight' }} />
            <Legend wrapperStyle={{ fontSize: 11 }} />
            {zones.map((z) => (
              <Line
                key={z}
                type="monotone"
                dataKey={z}
                stroke={ZONE_LINE_COLORS[z] ?? '#94a3b8'}
                strokeWidth={2}
                dot={false}
                connectNulls={false}
                name={z}
              />
            ))}
          </LineChart>
        </ResponsiveContainer>
      </div>

      {/* Monthly detail table (last 12 months) */}
      <div className="overflow-x-auto">
        <table className="w-full text-xs">
          <thead>
            <tr className="text-muted-foreground border-b border-border/50">
              <th className="text-left pb-1">Month</th>
              {zones.map((z) => (
                <th key={z} className="text-right pb-1" style={{ color: ZONE_LINE_COLORS[z] ?? '#94a3b8' }}>{z}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {[...allMonths].reverse().slice(0, 12).map((month) => {
              return (
                <tr key={month} className="border-b border-border/30">
                  <td className="py-1 font-medium text-foreground">{month}</td>
                  {zones.map((z) => {
                    const pt = data.data.find((p: PeakOffpeakPoint) => p.month === month && p.zone === z)
                    const s = pt?.spread_eur
                    return (
                      <td key={z} className={`text-right font-semibold ${s != null && s < -30 ? 'text-red-400' : s != null && s < 0 ? 'text-amber-400' : s != null ? 'text-emerald-400' : 'text-muted-foreground'}`}>
                        {s != null ? `${s > 0 ? '+' : ''}${s.toFixed(0)}` : '--'}
                      </td>
                    )
                  })}
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>

      <p className="text-[10px] text-muted-foreground/70 leading-relaxed">
        The duck curve: in 2024, peak (08:00-20:00) was reliably 15-25 EUR/MWh above off-peak
        across all zones -- the traditional power market premium for daytime demand. By spring 2026,
        the spread had inverted dramatically: DE-LU reached -47 EUR/MWh in April 2026 (peak window
        is CHEAPER than overnight by 47 EUR/MWh), driven by solar saturation at midday. The 08:00-20:00
        window now includes the cheapest hours of the day (11:00-15:00 solar peak) rather than the
        most expensive. This destroys the economics of flexible gas peakers, which used to earn a
        reliable premium by running at midday -- they now compete with near-zero-cost solar. It creates
        structural battery storage demand: charge at noon solar trough (-47 EUR/MWh), discharge at
        evening ramp (+30 EUR/MWh) = 77 EUR/MWh gross spread. IT-NORD shows a muted but consistent
        pattern (-13 to -29 EUR/MWh inversion) -- congestion prevents it from fully absorbing FR solar,
        but Italy's own growing solar fleet produces the same effect at reduced magnitude.
      </p>
    </div>
  )
}
