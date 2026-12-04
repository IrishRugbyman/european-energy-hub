import { useMemo, useState } from 'react'
import { createFileRoute } from '@tanstack/react-router'
import { useQuery } from '@tanstack/react-query'
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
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
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { StaleBanner } from '@/components/StaleBanner'
import { api, type HedgePolicy } from '@/lib/api'
import {
  HEDGE_HORIZONS,
  HEDGE_RATIOS,
  headline,
  monthlyChartRows,
  policyKey,
  rankPolicies,
  yearlyChartRows,
  type HedgeFamily,
  type PolicyMetric,
} from '@/lib/hedge'
import { CHART, SERIES, TOOLTIP_STYLE } from '@/lib/pricingTheme'
import { cn, fmt, fmtDelta } from '@/lib/utils'

export const Route = createFileRoute('/hedge')({
  component: HedgePage,
})

const C = { spot: SERIES.blue, policy: SERIES.amber, budget: SERIES.violet }
const EUR = ' €/MWh'

function HedgePage() {
  const [family, setFamily] = useState<HedgeFamily>('ladder')
  const [horizon, setHorizon] = useState<number>(12)
  const [ratio, setRatio] = useState<number>(100)
  const key = policyKey(family, horizon, ratio)

  const { data, isLoading, error } = useQuery({
    queryKey: ['hedge'],
    queryFn: api.hedge,
    staleTime: 15 * 60 * 1000,
  })

  // memoised on `data` so the `?? []` fallback is one stable array, not a new one per render
  const policies = useMemo(() => data?.policies ?? [], [data])
  const months = useMemo(() => data?.months ?? [], [data])
  const years = useMemo(() => data?.years ?? [], [data])
  const selected = policies.find((p) => p.policy === key)
  const head = useMemo(() => headline(policies, key), [policies, key])
  const monthly = useMemo(() => monthlyChartRows(months, key), [months, key])
  const yearly = useMemo(() => yearlyChartRows(years, key), [years, key])

  const select = (p: HedgePolicy) => {
    if (p.family === 'spot') return
    setFamily(p.family as HedgeFamily)
    if (p.family === 'ladder') setHorizon(p.horizon_m)
    setRatio(Math.round(p.ratio * 100))
  }

  return (
    <div className="p-4 h-full overflow-y-auto">
      <StaleBanner datasetKey="spreads" variant="inline" />
      <div className="max-w-6xl mx-auto space-y-4">
        <header className="space-y-1">
          <h1 className="text-xl font-semibold">Hedging policy backtest · TTF gas</h1>
          <p className="text-sm text-muted-foreground max-w-3xl">
            An industrial consumer burns the same gas volume every month and pays the monthly
            index on whatever it has not fixed in advance. Each policy below fixes part of that
            volume on the real ICE TTF curve: in equal monthly tranches over the months before
            delivery, or once a year at the Cal strip when the budget is set. Same deliveries
            for every policy (
            {months.length ? `${months[0].delivery_month.slice(0, 7)} to ${months[months.length - 1].delivery_month.slice(0, 7)}` : '...'}
            ), so the numbers compare.
          </p>
        </header>

        {isLoading && <p className="text-sm text-muted-foreground">Loading backtest...</p>}
        {error && <p className="text-sm text-destructive">Could not load the backtest: {String(error)}</p>}
        {!isLoading && !error && !policies.length && (
          <p className="text-sm text-muted-foreground">
            No backtest in the database yet: it is built by the twice-daily refresh.
          </p>
        )}

        {policies.length > 0 && (
          <>
            <Controls
              family={family}
              horizon={horizon}
              ratio={ratio}
              onFamily={setFamily}
              onHorizon={setHorizon}
              onRatio={setRatio}
            />

            <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
              <Kpi
                label="Mean cost vs spot"
                value={fmtDelta(head?.extraCost, 1, EUR)}
                sub={`${fmt(selected?.mean_cost, 1)} vs ${fmt(head ? selected!.mean_cost! - head.extraCost : null, 1)}${EUR}`}
                tone={head && head.extraCost > 0 ? 'bad' : 'good'}
              />
              <Kpi
                label="Cost dispersion, std dev"
                value={`${fmt(head?.stdPolicy, 1)} vs ${fmt(head?.stdSpot, 1)}`}
                sub={head ? `${head.stdCutPct >= 0 ? 'cuts' : 'adds'} ${fmt(Math.abs(head.stdCutPct), 0)} % of spot's dispersion` : ''}
                tone={head && head.stdCutPct > 0 ? 'good' : 'bad'}
              />
              <Kpi
                label="Worst month"
                value={fmt(selected?.max_cost, 1, EUR)}
                sub={`spot's worst: ${fmt(policies.find((p) => p.policy === 'spot')?.max_cost, 1, EUR)}`}
              />
              <Kpi
                label="Worst year vs budget"
                value={fmt(head?.budgetMissPolicy, 1, EUR)}
                sub={`spot: ${fmt(head?.budgetMissSpot, 1, EUR)} off the Cal budget`}
              />
            </div>

            <Card>
              <CardHeader>
                <CardTitle>Monthly cost: {selected?.label ?? key}</CardTitle>
                <CardDescription>
                  €/MWh paid per delivery month. Spot is the month contract's final settlement; the
                  budget line is the Cal strip fixed on the first trading day of October the year
                  before.
                </CardDescription>
              </CardHeader>
              <CardContent className="h-80">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={monthly} margin={{ top: 5, right: 10, bottom: 0, left: -10 }}>
                    <CartesianGrid stroke={CHART.grid} strokeDasharray="3 3" />
                    <XAxis dataKey="month" stroke={CHART.axisLine} tick={{ fill: CHART.axisText, fontSize: 11 }} minTickGap={24} />
                    <YAxis stroke={CHART.axisLine} tick={{ fill: CHART.axisText, fontSize: 11 }} />
                    <Tooltip {...TOOLTIP_STYLE} formatter={(v) => fmt(typeof v === 'number' ? v : null, 1, EUR)} />
                    <Legend wrapperStyle={{ fontSize: 12 }} />
                    <Line type="stepAfter" dataKey="budget" name="Cal budget" stroke={C.budget} strokeDasharray="5 4" dot={false} strokeWidth={1.5} />
                    <Line type="linear" dataKey="spot" name="Spot (index)" stroke={C.spot} dot={false} strokeWidth={1.8} />
                    <Line type="linear" dataKey="policy" name={selected?.label ?? key} stroke={C.policy} dot={false} strokeWidth={2.2} connectNulls={false} />
                  </LineChart>
                </ResponsiveContainer>
              </CardContent>
            </Card>

            <div className="grid lg:grid-cols-2 gap-4">
              <Card>
                <CardHeader>
                  <CardTitle>Calendar years against the budget</CardTitle>
                  <CardDescription>Volume-weighted average cost per full year, €/MWh.</CardDescription>
                </CardHeader>
                <CardContent className="h-72">
                  {yearly.length ? (
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={yearly} margin={{ top: 5, right: 10, bottom: 0, left: -10 }}>
                        <CartesianGrid stroke={CHART.grid} strokeDasharray="3 3" />
                        <XAxis dataKey="year" stroke={CHART.axisLine} tick={{ fill: CHART.axisText, fontSize: 11 }} />
                        <YAxis stroke={CHART.axisLine} tick={{ fill: CHART.axisText, fontSize: 11 }} />
                        <Tooltip {...TOOLTIP_STYLE} formatter={(v) => fmt(typeof v === 'number' ? v : null, 1, EUR)} />
                        <Legend wrapperStyle={{ fontSize: 12 }} />
                        <Bar dataKey="spot" name="Spot" fill={C.spot} />
                        <Bar dataKey="policy" name="Policy" fill={C.policy} />
                        <Bar dataKey="budget" name="Cal budget" fill={C.budget} />
                      </BarChart>
                    </ResponsiveContainer>
                  ) : (
                    <p className="text-sm text-muted-foreground">No complete calendar year yet.</p>
                  )}
                </CardContent>
              </Card>
              <Purchases policy={key} months={months.map((m) => m.delivery_month)} />
            </div>

            <PolicyTable policies={policies} selected={key} onSelect={select} />
            <Notes />
          </>
        )}
      </div>
    </div>
  )
}

function Segmented<T extends string | number>({
  label,
  options,
  value,
  onChange,
  render,
}: {
  label: string
  options: readonly T[]
  value: T
  onChange: (v: T) => void
  render: (v: T) => string
}) {
  return (
    <div className="flex items-center gap-2">
      <span className="text-xs uppercase tracking-wide text-muted-foreground">{label}</span>
      <div className="flex gap-1">
        {options.map((o) => (
          <Button key={String(o)} size="sm" variant={o === value ? 'default' : 'outline'} onClick={() => onChange(o)}>
            {render(o)}
          </Button>
        ))}
      </div>
    </div>
  )
}

function Controls(props: {
  family: HedgeFamily
  horizon: number
  ratio: number
  onFamily: (f: HedgeFamily) => void
  onHorizon: (h: number) => void
  onRatio: (r: number) => void
}) {
  return (
    <Card>
      <CardContent className="p-4 flex flex-wrap gap-x-6 gap-y-3">
        <Segmented<HedgeFamily>
          label="Policy"
          options={['ladder', 'budget']}
          value={props.family}
          onChange={props.onFamily}
          render={(f) => (f === 'ladder' ? 'Monthly tranches' : 'Annual budget (Cal)')}
        />
        {props.family === 'ladder' && (
          <Segmented<number>
            label="Horizon"
            options={HEDGE_HORIZONS}
            value={props.horizon}
            onChange={props.onHorizon}
            render={(h) => `${h} m`}
          />
        )}
        <Segmented<number>
          label="Hedged"
          options={HEDGE_RATIOS}
          value={props.ratio}
          onChange={props.onRatio}
          render={(r) => `${r} %`}
        />
      </CardContent>
    </Card>
  )
}

function Kpi({ label, value, sub, tone }: { label: string; value: string; sub?: string; tone?: 'good' | 'bad' }) {
  return (
    <Card>
      <CardContent className="p-4 space-y-1">
        <div className="text-xs uppercase tracking-wide text-muted-foreground">{label}</div>
        <div
          className={cn(
            'text-lg font-semibold font-mono',
            tone === 'good' && 'text-emerald-400',
            tone === 'bad' && 'text-red-400',
          )}
        >
          {value}
        </div>
        {sub && <div className="text-xs text-muted-foreground">{sub}</div>}
      </CardContent>
    </Card>
  )
}

function Purchases({ policy, months }: { policy: string; months: string[] }) {
  const [month, setMonth] = useState<string | null>(null)
  const active = month ?? months[0] ?? null
  const { data, isLoading } = useQuery({
    queryKey: ['hedgePurchases', policy, active],
    queryFn: () => api.hedgePurchases(policy, active!),
    enabled: active != null,
    staleTime: 15 * 60 * 1000,
  })
  const points = (data?.purchases ?? []).map((p) => ({
    t: new Date(p.trade_date).getTime(),
    price: p.price,
    date: p.trade_date,
  }))
  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center justify-between gap-2">
          <span>The trades behind one month</span>
          <select
            className="bg-card border border-border rounded px-2 py-1 text-sm font-mono"
            value={active ?? ''}
            onChange={(e) => setMonth(e.target.value)}
          >
            {months.map((m) => (
              <option key={m} value={m}>
                {m.slice(0, 7)}
              </option>
            ))}
          </select>
        </CardTitle>
        <CardDescription>
          Each dot is a tranche bought for that delivery month; the line is the index it would
          otherwise have paid.
        </CardDescription>
      </CardHeader>
      <CardContent className="h-72">
        {isLoading ? (
          <p className="text-sm text-muted-foreground">Loading...</p>
        ) : points.length === 0 ? (
          <p className="text-sm text-muted-foreground">
            This policy buys nothing in advance for {active?.slice(0, 7)}.
          </p>
        ) : (
          <ResponsiveContainer width="100%" height="100%">
            <ScatterChart margin={{ top: 5, right: 10, bottom: 0, left: -10 }}>
              <CartesianGrid stroke={CHART.grid} strokeDasharray="3 3" />
              <XAxis
                dataKey="t"
                type="number"
                domain={['dataMin', 'dataMax']}
                scale="time"
                stroke={CHART.axisLine}
                tick={{ fill: CHART.axisText, fontSize: 11 }}
                tickFormatter={(t: number) => new Date(t).toISOString().slice(0, 7)}
              />
              <YAxis dataKey="price" stroke={CHART.axisLine} tick={{ fill: CHART.axisText, fontSize: 11 }} />
              <Tooltip
                {...TOOLTIP_STYLE}
                formatter={(v, name) => (name === 'price' ? fmt(typeof v === 'number' ? v : null, 2, EUR) : String(v))}
                labelFormatter={() => ''}
              />
              {data?.spot != null && (
                <ReferenceLine
                  y={data.spot}
                  stroke={C.spot}
                  strokeDasharray="4 3"
                  label={{ value: `index ${fmt(data.spot, 1)}`, fill: CHART.axisText, fontSize: 11, position: 'insideTopRight' }}
                />
              )}
              <Scatter data={points} fill={C.policy} name="price" />
            </ScatterChart>
          </ResponsiveContainer>
        )}
      </CardContent>
    </Card>
  )
}

const COLUMNS: { metric: PolicyMetric; label: string }[] = [
  { metric: 'mean_cost', label: 'Mean' },
  { metric: 'std_cost', label: 'Std dev' },
  { metric: 'max_cost', label: 'Worst month' },
  { metric: 'max_year_vs_budget', label: 'Worst year vs budget' },
]

function PolicyTable({
  policies,
  selected,
  onSelect,
}: {
  policies: HedgePolicy[]
  selected: string
  onSelect: (p: HedgePolicy) => void
}) {
  const [sortBy, setSortBy] = useState<PolicyMetric>('std_cost')
  const rows = rankPolicies(policies, sortBy)
  return (
    <Card>
      <CardHeader>
        <CardTitle>Every policy</CardTitle>
        <CardDescription>€/MWh. Click a column to sort (lower is better), a row to chart it.</CardDescription>
      </CardHeader>
      <CardContent className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="text-left text-xs uppercase tracking-wide text-muted-foreground border-b border-border">
              <th className="py-2 pr-4 font-medium">Policy</th>
              {COLUMNS.map((c) => (
                <th key={c.metric} className="py-2 px-2 font-medium text-right">
                  <button className={cn('hover:text-foreground', sortBy === c.metric && 'text-foreground')} onClick={() => setSortBy(c.metric)}>
                    {c.label}
                    {sortBy === c.metric ? ' ↑' : ''}
                  </button>
                </th>
              ))}
              <th className="py-2 pl-2 font-medium text-right">vs spot</th>
            </tr>
          </thead>
          <tbody className="font-mono">
            {rows.map((p) => (
              <tr
                key={p.policy}
                onClick={() => onSelect(p)}
                className={cn(
                  'border-b border-border/50',
                  p.family !== 'spot' && 'cursor-pointer hover:bg-accent/40',
                  p.policy === selected && 'bg-accent/60',
                )}
              >
                <td className="py-1.5 pr-4 font-sans">{p.label}</td>
                {COLUMNS.map((c) => (
                  <td key={c.metric} className="py-1.5 px-2 text-right">
                    {fmt(p[c.metric], 1)}
                  </td>
                ))}
                <td className="py-1.5 pl-2 text-right">{fmtDelta(p.vs_spot, 1)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </CardContent>
    </Card>
  )
}

function Notes() {
  return (
    <Card>
      <CardHeader>
        <CardTitle>How to read it, and what it leaves out</CardTitle>
      </CardHeader>
      <CardContent className="text-sm text-muted-foreground space-y-2 max-w-4xl">
        <p>
          Hedging is not meant to beat the market: if the forward is an unbiased forecast, no
          policy lowers the expected cost. What a policy buys is a narrower, more predictable
          cost. This window shows the price of that: the deliveries start in 2023, so every
          long ladder bought much of its volume during the 2021-22 crisis and paid well above
          a spot market that had already collapsed. Industrial buyers lived exactly this in 2023.
        </p>
        <p>
          <span className="text-foreground">Data.</span> ICE TTF month and Cal settlements via
          DB.nomics. The monthly index is the month contract's final settlement, two London
          business days before delivery. DB.nomics holds no contract that expired before late
          2022, so deliveries before 2023 cannot be backtested with a 24-month ladder.
        </p>
        <p>
          <span className="text-foreground">Not modelled.</span> Margin calls on the futures (a
          liquidity cost, large in 2022), transaction costs, the basis between TTF and the gas
          actually delivered to a site, and volume risk (a plant that stops leaves its hedge open).
        </p>
      </CardContent>
    </Card>
  )
}
