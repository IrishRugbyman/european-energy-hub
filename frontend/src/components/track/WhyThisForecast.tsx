import { useMemo, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  LabelList,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { api, type TrackRecordImportance } from '@/lib/api'
import { CHART, TOOLTIP_STYLE } from '@/lib/pricingTheme'
import {
  blendShares,
  explainTerms,
  familyHint,
  familyLabel,
  hourLabels,
  importanceBars,
  modelLabel,
  subsetLabel,
  waterfall,
  waterfallDomain,
} from '@/lib/trackRecord'
import { fmt } from '@/lib/utils'

const STALE = 15 * 60 * 1000
const SELECT = 'min-w-0 max-w-full truncate rounded-md border border-border bg-background px-2 py-1 text-sm'
const EXPLAIN_EMPTY = 'No explained live forecast yet. The first is issued at 10:50 Berlin.'

const eur = (v: number, d = 1) => `${v >= 0 ? '' : '-'}${fmt(Math.abs(v), d)}`

const stepText = (b: { kind: string; value: number }) =>
  `${b.kind === 'delta' && b.value >= 0 ? '+' : ''}${eur(b.value)}`

export function WhyThisForecast() {
  return (
    <div className="space-y-4" data-testid="why-this-forecast">
      <Explain />
      <Importance />
    </div>
  )
}

// ---------------------------------------------------------------- one forecast

function Explain() {
  const [model, setModel] = useState<string | null>(null)
  const [day, setDay] = useState<string | null>(null)
  const [hour, setHour] = useState<number | null>(null) // null = the day's mean
  const q = useQuery({
    queryKey: ['track-record', 'explain', model, day],
    queryFn: () => api.trackRecordExplain(model, day),
    staleTime: STALE,
    retry: false,
  })
  const d = q.data
  const hours = useMemo(() => d?.hours ?? [], [d])
  const labels = useMemo(() => hourLabels(hours), [hours])
  const terms = useMemo(() => explainTerms(hours, hour), [hours, hour])
  const bars = useMemo(
    () => (terms && d ? waterfall(terms, d.families).map((b) => ({ ...b, text: stepText(b) })) : []),
    [terms, d],
  )
  const domain = useMemo(() => waterfallDomain(bars), [bars])
  const shares = useMemo(() => blendShares(d?.blend, hour), [d, hour])
  const days = d?.available.find((a) => a.model === d.model)?.days ?? []

  return (
    <Card>
      <CardHeader>
        <CardTitle>Why this forecast</CardTitle>
        <CardDescription>
          How the issued median is built, in €/MWh: the gas-plant cost plus the model&apos;s average
          markup, then one step per group of inputs. The steps describe what the model used, not
          what caused the price.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-3">
        {q.isLoading && <p className="text-sm text-muted-foreground">Loading...</p>}
        {q.error && <p className="text-sm text-destructive">Could not load the explanation: {String(q.error)}</p>}
        {d && !d.hours.length && (
          <p className="text-sm text-muted-foreground max-w-3xl" data-testid="explain-empty">
            {d.available.length ? 'No explanation is stored for this selection.' : EXPLAIN_EMPTY}
          </p>
        )}
        {d && d.hours.length > 0 && (
          <>
            <div className="flex flex-wrap items-center gap-3 text-sm">
              <label className="flex min-w-0 max-w-full items-center gap-1">
                Model
                <select
                  className={SELECT}
                  value={d.model ?? ''}
                  onChange={(e) => {
                    setModel(e.target.value)
                    setDay(null)
                    setHour(null)
                  }}
                >
                  {d.available.map((a) => (
                    <option key={a.model} value={a.model}>
                      {modelLabel(a.model)}
                    </option>
                  ))}
                </select>
              </label>
              <label className="flex min-w-0 max-w-full items-center gap-1">
                Delivery day
                <select
                  className={SELECT}
                  value={d.day ?? ''}
                  onChange={(e) => {
                    setDay(e.target.value)
                    setHour(null)
                  }}
                >
                  {days.map((x) => (
                    <option key={x} value={x}>
                      {x}
                    </option>
                  ))}
                </select>
              </label>
              <label className="flex min-w-0 max-w-full items-center gap-1">
                Hour
                <select
                  className={SELECT}
                  value={hour ?? 'mean'}
                  onChange={(e) => setHour(e.target.value === 'mean' ? null : Number(e.target.value))}
                >
                  <option value="mean">Daily mean</option>
                  {labels.map((l, i) => (
                    <option key={l} value={i}>
                      {l}
                    </option>
                  ))}
                </select>
              </label>
            </div>
            <div style={{ height: 40 + bars.length * 32 }} data-testid="waterfall">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={bars} layout="vertical" margin={{ top: 0, right: 56, bottom: 0, left: 0 }}>
                  <CartesianGrid stroke={CHART.grid} strokeDasharray="3 3" horizontal={false} />
                  <XAxis
                    type="number"
                    domain={domain}
                    allowDataOverflow
                    stroke={CHART.axisLine}
                    tick={{ fill: CHART.axisText, fontSize: 11 }}
                  />
                  <YAxis
                    type="category"
                    dataKey="label"
                    width={150}
                    interval={0}
                    stroke={CHART.axisLine}
                    tick={{ fill: CHART.axisText, fontSize: 11 }}
                  />
                  <Tooltip
                    {...TOOLTIP_STYLE}
                    cursor={{ fill: 'transparent' }}
                    formatter={(_v, _n, item) => {
                      const b = item.payload as (typeof bars)[number]
                      return [`${stepText(b)} €/MWh`, b.label]
                    }}
                    labelFormatter={() => ''}
                  />
                  <Bar dataKey="range" isAnimationActive={false}>
                    {bars.map((b) => (
                      <Cell key={b.key} fill={b.color} />
                    ))}
                    <LabelList
                      dataKey="text"
                      position="right"
                      style={{ fill: CHART.axisText, fontSize: 11 }}
                    />
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
            <p className="text-xs text-muted-foreground">
              {hour == null ? 'Mean over the day' : `Hour ${labels[hour]} Berlin`}, delivery day {d.day}
              {d.issued_at && `, issued ${d.issued_at.slice(0, 16).replace('T', ' ')} UTC`}. The last bar is the issued median.
              {domain[0] !== 0 && ` The axis starts at ${domain[0]}, not at zero.`}
            </p>
            {shares.length > 0 && (
              <p className="text-xs text-muted-foreground" data-testid="blend-weights">
                <span className="text-foreground">Weights in this blend.</span>{' '}
                {shares.map((s) => `${modelLabel(s.model)} ${(s.share * 100).toFixed(0)}%`).join('; ')}.
                At the median; other quantile levels have their own weights.
              </p>
            )}
            <ul className="grid gap-1 text-xs text-muted-foreground sm:grid-cols-2">
              {['base', ...d.families].map((f) => (
                <li key={f}>
                  <span className="text-foreground">{familyLabel(f)}.</span> {familyHint(f)}
                </li>
              ))}
            </ul>
          </>
        )}
      </CardContent>
    </Card>
  )
}

// ---------------------------------------------------------------- average importance

function Importance() {
  const [model, setModel] = useState<string | null>(null)
  const [subset, setSubset] = useState('all')
  const q = useQuery({
    queryKey: ['track-record', 'importance', model],
    queryFn: () => api.trackRecordImportance(model),
    staleTime: STALE,
    retry: false,
  })
  const d: TrackRecordImportance | undefined = q.data
  const current = d?.subsets.find((s) => s.subset === subset) ?? d?.subsets[0]
  const bars = useMemo(() => importanceBars(current), [current])

  return (
    <Card>
      <CardHeader>
        <CardTitle>What moves the forecast on average</CardTitle>
        <CardDescription>
          Mean absolute size of each group&apos;s step, in €/MWh, over the stored backtest (a
          reconstruction, not live). Residual load is load minus weather-derived wind and solar, so
          part of the wind and solar effect is inside it.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-3">
        {q.isLoading && <p className="text-sm text-muted-foreground">Loading...</p>}
        {q.error && <p className="text-sm text-destructive">Could not load the importance: {String(q.error)}</p>}
        {d && !d.subsets.length && (
          <p className="text-sm text-muted-foreground" data-testid="importance-empty">
            No explained backtest is stored yet.
          </p>
        )}
        {d && current && (
          <>
            <div className="flex flex-wrap items-center gap-3 text-sm">
              <label className="flex min-w-0 max-w-full items-center gap-1">
                Model
                <select
                  className={SELECT}
                  value={d.model ?? ''}
                  onChange={(e) => {
                    setModel(e.target.value)
                    setSubset('all')
                  }}
                >
                  {d.available.map((m) => (
                    <option key={m} value={m}>
                      {modelLabel(m)}
                    </option>
                  ))}
                </select>
              </label>
              <label className="flex min-w-0 max-w-full items-center gap-1">
                Hours
                <select className={SELECT} value={current.subset} onChange={(e) => setSubset(e.target.value)}>
                  {d.subsets.map((s) => (
                    <option key={s.subset} value={s.subset}>
                      {subsetLabel(s.subset)} ({s.n_hours.toLocaleString('en-GB')} h)
                    </option>
                  ))}
                </select>
              </label>
            </div>
            <div style={{ height: 40 + bars.length * 34 }} data-testid="importance-chart">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={bars} layout="vertical" margin={{ top: 0, right: 24, bottom: 0, left: 10 }}>
                  <CartesianGrid stroke={CHART.grid} strokeDasharray="3 3" horizontal={false} />
                  <XAxis type="number" stroke={CHART.axisLine} tick={{ fill: CHART.axisText, fontSize: 11 }} unit=" €" />
                  <YAxis
                    type="category"
                    dataKey="label"
                    width={190}
                    stroke={CHART.axisLine}
                    tick={{ fill: CHART.axisText, fontSize: 11 }}
                  />
                  <Tooltip
                    {...TOOLTIP_STYLE}
                    cursor={{ fill: 'transparent' }}
                    formatter={(v, _n, item) => [
                      `${fmt(v as number, 2)} €/MWh (mean signed ${eur((item.payload as { mean: number }).mean, 2)})`,
                      'Mean absolute',
                    ]}
                  />
                  <Bar dataKey="meanAbs" isAnimationActive={false}>
                    {bars.map((b) => (
                      <Cell key={b.family} fill={b.color} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
            <p className="text-xs text-muted-foreground">
              {subsetLabel(current.subset)}: {current.n_hours.toLocaleString('en-GB')} hours of {modelLabel(d.model ?? '')}.
              Subsets overlap (a price spike can fall on a working day).
            </p>
          </>
        )}
      </CardContent>
    </Card>
  )
}
