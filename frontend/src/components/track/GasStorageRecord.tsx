import { useMemo, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import {
  Area,
  CartesianGrid,
  ComposedChart,
  Legend,
  Line,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { api, type GasRecordResponse, type GasRecordScore } from '@/lib/api'
import {
  GAS_MODEL_INFO,
  GAS_STATUS,
  fmtBcf,
  gasModelLabel,
  gasPairedText,
  historyPoints,
  latestRows,
  regionLabel,
  scoreRows,
  yearRows,
} from '@/lib/gasRecord'
import { CHART, SERIES, TOOLTIP_STYLE } from '@/lib/pricingTheme'
import { fmtCov } from '@/lib/trackRecord'
import { cn, fmt } from '@/lib/utils'

const utc = (iso: string) => `${iso.slice(0, 16).replace('T', ' ')} UTC`

export function GasStorageRecord() {
  const q = useQuery({ queryKey: ['track-record', 'gas-storage'], queryFn: api.trackRecordGas, staleTime: 15 * 60 * 1000 })
  const [region, setRegion] = useState('lower48')
  if (q.isLoading) return <p className="text-sm text-muted-foreground">Loading the gas storage record...</p>
  if (q.error || !q.data) {
    return <p className="text-sm text-destructive">Could not load the gas storage record: {String(q.error)}</p>
  }
  const r = q.data
  return (
    <div className="space-y-4">
      <div className="space-y-1">
        <p className="text-sm text-muted-foreground max-w-3xl">
          Every week the EIA reports how much natural gas went into or out of US underground
          storage. This is a forecast of that number, in billion cubic feet (Bcf), logged 24 hours
          before the report. A minus sign is a withdrawal.
        </p>
        <p className="text-xs text-muted-foreground" data-testid="gas-status">
          {r.first_issue
            ? `Live since ${r.first_issue.slice(0, 10)}: ${r.n_issued} issued, ${r.n_scored} scored`
            : 'Live record: no forecast issued yet'}
          {r.built_at && ` · table built ${utc(r.built_at)}`}
        </p>
      </div>
      {r.build_error && (
        <p className="text-sm text-destructive border border-destructive/40 rounded-md p-3" role="alert">
          The last refresh could not build this record ({r.build_error}). An empty table below does
          not mean that no forecast was issued.
        </p>
      )}
      <LatestWeek r={r} />
      <div className="flex flex-wrap gap-1" role="group" aria-label="Region">
        {r.regions.map((x) => (
          <Button key={x} size="sm" variant={x === region ? 'default' : 'outline'} aria-pressed={x === region} onClick={() => setRegion(x)}>
            {regionLabel(x)}
          </Button>
        ))}
      </div>
      <History r={r} region={region} />
      <Scores r={r} region={region} />
      <Years r={r} region={region} />
      <GasMethods r={r} />
    </div>
  )
}

function LatestWeek({ r }: { r: GasRecordResponse }) {
  const rows = useMemo(() => latestRows(r), [r])
  const total = rows[0]?.main
  const rules = r.models.filter((m) => m !== r.headline)
  return (
    <Card>
      <CardHeader>
        <CardTitle>Latest forecast</CardTitle>
        <CardDescription>
          {total
            ? `Week ending ${total.week_ending}, issued ${utc(total.issued_at)}, report ${utc(total.release_at)}: ${GAS_STATUS[total.status] ?? total.status}.`
            : 'Change in working gas, lower 48 and five regions.'}
        </CardDescription>
      </CardHeader>
      <CardContent className="overflow-x-auto">
        {!total ? (
          <p className="text-sm text-muted-foreground max-w-3xl" data-testid="gas-latest-empty">
            No forecast has been issued yet. One is logged 24 hours before each report, usually on a
            Wednesday, and scored when the report is out. Until then the backtest below is the only
            evidence, and it is reconstructed, not live.
          </p>
        ) : (
          <table className="w-full text-sm" data-testid="gas-latest">
            <thead>
              <tr className="text-xs text-muted-foreground border-b border-border">
                <th className="text-left font-normal py-1 pr-3">Bcf</th>
                <th className="text-right font-normal px-2">Forecast</th>
                <th className="text-right font-normal px-2">80% range</th>
                {rules.map((m) => (
                  <th key={m} className="text-right font-normal px-2">{gasModelLabel(m)}</th>
                ))}
                <th className="text-right font-normal pl-2">Reported</th>
              </tr>
            </thead>
            <tbody className="font-mono">
              {rows.map(({ region, main, others }) => (
                <tr key={region} className="border-b border-border/50">
                  <td className={cn('py-1.5 pr-3 font-sans', region === 'lower48' && 'font-medium')}>{regionLabel(region)}</td>
                  <td className="px-2 text-right font-medium text-foreground">{fmtBcf(main.point)}</td>
                  <td className="px-2 text-right whitespace-nowrap">{fmtBcf(main.p10)} to {fmtBcf(main.p90)}</td>
                  {rules.map((m) => (
                    <td key={m} className="px-2 text-right text-muted-foreground">{fmtBcf(others[m]?.point)}</td>
                  ))}
                  <td className="pl-2 text-right">{fmtBcf(main.actual)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </CardContent>
    </Card>
  )
}

function History({ r, region }: { r: GasRecordResponse; region: string }) {
  const points = useMemo(() => historyPoints(r.history, region), [r.history, region])
  const firstLive = points.find((p) => p.live)?.week
  if (!points.length) return null
  return (
    <Card>
      <CardHeader>
        <CardTitle>Forecast against report, {regionLabel(region)}</CardTitle>
        <CardDescription>
          Weekly change, last {points.length} weeks, with the 80% range.{' '}
          {firstLive ? 'Right of the dashed line the forecasts are live; before it they are backtest.' : 'All backtest until the first live forecast.'}
        </CardDescription>
      </CardHeader>
      <CardContent className="h-80">
        <ResponsiveContainer width="100%" height="100%">
          <ComposedChart data={points} margin={{ top: 5, right: 10, bottom: 0, left: -10 }}>
            <CartesianGrid stroke={CHART.grid} strokeDasharray="3 3" />
            <XAxis dataKey="week" stroke={CHART.axisLine} tick={{ fill: CHART.axisText, fontSize: 11 }} minTickGap={40} />
            <YAxis stroke={CHART.axisLine} tick={{ fill: CHART.axisText, fontSize: 11 }} />
            <Tooltip {...TOOLTIP_STYLE} labelFormatter={(l) => `Week ending ${l}`} formatter={bcfTooltip} />
            <Legend wrapperStyle={{ fontSize: 12 }} />
            <ReferenceLine y={0} stroke={CHART.axisLine} />
            {firstLive && <ReferenceLine x={firstLive} stroke={CHART.axisLine} strokeDasharray="4 3" />}
            <Area type="monotone" dataKey="band" name="80% range" stroke="none" fill={SERIES.blue} fillOpacity={0.2} isAnimationActive={false} />
            <Line type="monotone" dataKey="forecast" name="Forecast" stroke={SERIES.blue} dot={false} strokeWidth={2} isAnimationActive={false} />
            <Line type="monotone" dataKey="actual" name="Reported" stroke={SERIES.amber} dot={{ r: 2 }} strokeWidth={1} connectNulls={false} isAnimationActive={false} />
          </ComposedChart>
        </ResponsiveContainer>
      </CardContent>
    </Card>
  )
}

function bcfTooltip(v: unknown): string {
  if (Array.isArray(v)) return `${fmtBcf(v[0] as number)} to ${fmtBcf(v[1] as number)} Bcf`
  return typeof v === 'number' ? `${fmtBcf(v)} Bcf` : '--'
}

const COLS: { key: 'mae' | 'crps' | 'bias' | 'cov80' | 'cov98'; label: string; cov?: boolean }[] = [
  { key: 'mae', label: 'Mean error' },
  { key: 'crps', label: 'CRPS' },
  { key: 'bias', label: 'Bias' },
  { key: 'cov80', label: 'In 80%', cov: true },
  { key: 'cov98', label: 'In 98%', cov: true },
]

function Scores({ r, region }: { r: GasRecordResponse; region: string }) {
  const rows = useMemo(() => scoreRows(r, region), [r, region])
  const bt = rows.find((x) => x.backtest)?.backtest
  const cells = (s: GasRecordScore | undefined, model: string) => (
    <>
      <td className="py-1.5 px-2 text-right border-l border-border">{s?.n_weeks ?? 0}</td>
      {COLS.map((c) => (
        <td key={c.key} className="py-1.5 px-2 text-right">{c.cov ? fmtCov(s?.[c.key]) : fmt(s?.[c.key], 1)}</td>
      ))}
      <td className="py-1.5 px-2 text-left font-sans text-xs whitespace-nowrap">
        {gasPairedText(s, model === r.baseline, r.min_paired_weeks)}
      </td>
    </>
  )
  return (
    <Card>
      <CardHeader>
        <CardTitle>Accuracy, {regionLabel(region)}: live next to the backtest</CardTitle>
        <CardDescription>
          Mean absolute error, CRPS (the error of the whole distribution) and bias in Bcf, closer to zero is
          better. "In 80%" is the share of weeks inside the 80% range and should be near 80%. The
          last column is the CRPS difference to the degree-day rule, tested once {r.min_paired_weeks} weeks are scored.
        </CardDescription>
      </CardHeader>
      <CardContent className="overflow-x-auto">
        <table className="w-full text-sm" data-testid="gas-scores">
          <thead>
            <tr className="text-xs text-muted-foreground">
              <th rowSpan={2} className="text-left font-normal pr-4 align-bottom">Forecast</th>
              <th colSpan={COLS.length + 2} className="text-left font-medium text-foreground pb-1 border-l border-border pl-2">Live</th>
              <th colSpan={COLS.length + 2} className="text-left font-medium text-foreground pb-1 border-l border-border pl-2">
                Backtest{bt && ` ${bt.first_week} to ${bt.last_week}`}
              </th>
            </tr>
            <tr className="text-xs text-muted-foreground border-b border-border">
              {['live', 'backtest'].map((g) => (
                <ScoreHeads key={g} />
              ))}
            </tr>
          </thead>
          <tbody className="font-mono">
            {rows.map(({ model, live, backtest }) => (
              <tr key={model} className="border-b border-border/50">
                <td className="py-1.5 pr-4 font-sans whitespace-nowrap" title={GAS_MODEL_INFO[model]?.desc}>{gasModelLabel(model)}</td>
                {cells(live, model)}
                {cells(backtest, model)}
              </tr>
            ))}
          </tbody>
        </table>
        {r.backtest_run_id && (
          <p className="text-xs text-muted-foreground mt-3">
            Backtest run <span className="font-mono">{r.backtest_run_id}</span>: a reference, reconstructed
            after the fact, not a record.
          </p>
        )}
      </CardContent>
    </Card>
  )
}

function ScoreHeads() {
  return (
    <>
      <th className="px-2 py-1 text-right font-normal border-l border-border">Weeks</th>
      {COLS.map((c) => (
        <th key={c.key} className="px-2 py-1 text-right font-normal whitespace-nowrap">{c.label}</th>
      ))}
      <th className="px-2 py-1 text-left font-normal whitespace-nowrap">CRPS vs rule</th>
    </>
  )
}

function Years({ r, region }: { r: GasRecordResponse; region: string }) {
  const rows = useMemo(() => yearRows(r, region), [r, region])
  if (!rows.length) return null
  return (
    <Card>
      <CardHeader>
        <CardTitle>Backtest by year, {regionLabel(region)}</CardTitle>
        <CardDescription>Mean absolute error in Bcf: the model against the degree-day rule.</CardDescription>
      </CardHeader>
      <CardContent className="overflow-x-auto">
        <table className="text-sm" data-testid="gas-years">
          <thead>
            <tr className="text-xs text-muted-foreground border-b border-border">
              <th className="text-left font-normal py-1 pr-6">Year</th>
              <th className="text-right font-normal px-4">Weeks</th>
              <th className="text-right font-normal px-4">{gasModelLabel(r.headline)}</th>
              <th className="text-right font-normal px-4">{gasModelLabel(r.baseline)}</th>
              <th className="text-right font-normal pl-4">In 80% range</th>
            </tr>
          </thead>
          <tbody className="font-mono">
            {rows.map((y) => (
              <tr key={y.year} className="border-b border-border/50">
                <td className="py-1 pr-6">{y.year}</td>
                <td className="px-4 text-right">{y.weeks}</td>
                <td className="px-4 text-right">{fmt(y.headline.mae, 1)}</td>
                <td className="px-4 text-right">{fmt(y.baseline?.mae, 1)}</td>
                <td className="pl-4 text-right">{fmtCov(y.headline.cov80)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </CardContent>
    </Card>
  )
}

function GasMethods({ r }: { r: GasRecordResponse }) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>How this record is made</CardTitle>
      </CardHeader>
      <CardContent className="text-sm text-muted-foreground space-y-2 max-w-4xl">
        <p>
          <span className="text-foreground">What it knows.</span> The storage week's weather is already
          over when the forecast is made: NOAA publishes each day's degree days two days later, so no
          weather forecast is needed. The rest is past reports, the calendar and how full storage is.
          States are weighted by their gas use two years earlier.
        </p>
        <p>
          <span className="text-foreground">What it is scored on.</span> The change EIA printed that day,
          not later revisions. A change caused by gas being reclassified counts as an error, as no
          weather model can see it.
        </p>
        <p>
          <span className="text-foreground">Choice of model.</span> The rules were fixed before any
          forecast was scored. It had to beat the {gasModelLabel(r.baseline).toLowerCase()} and did. It is not
          claimed to beat the market: traders also see pipeline flows and analysts' estimates.
        </p>
        <p>
          <span className="text-foreground">Ledger.</span> Forecasts are logged once in the same
          insert-only table as the power price forecasts. Data: EIA and NOAA.
        </p>
      </CardContent>
    </Card>
  )
}
