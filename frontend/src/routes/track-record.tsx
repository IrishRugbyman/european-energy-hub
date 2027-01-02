import { useMemo, useState } from 'react'
import { createFileRoute, useNavigate } from '@tanstack/react-router'
import { useQuery } from '@tanstack/react-query'
import {
  Area,
  CartesianGrid,
  ComposedChart,
  Legend,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { api, type TrackRecordBacktest, type TrackRecordLatestModel, type TrackRecordSummary } from '@/lib/api'
import { CHART, SERIES, TOOLTIP_STYLE } from '@/lib/pricingTheme'
import {
  deskSearch,
  MODEL_COLORS,
  MODEL_INFO,
  backtestLabel,
  EVIDENCE_LEVEL,
  backtestPairedText,
  cumulativeCrps,
  evidenceText,
  fanHitRate,
  fanRows,
  fmtCov,
  fmtEvalue,
  groupLatest,
  isDescribed,
  liveLabel,
  LOAD_BACKUP_NOTE,
  metricRows,
  modelLabel,
  orderByModels,
  pairedText,
  TABPFN_NOTICE,
} from '@/lib/trackRecord'
import { cn, fmt, fmtPct } from '@/lib/utils'
import { BatteryRecord } from '@/components/track/BatteryRecord'
import { ReserveRecord } from '@/components/track/ReserveRecord'
import { GasStorageRecord } from '@/components/track/GasStorageRecord'
import { HubCallsRecord } from '@/components/track/HubCallsRecord'
import { HeatCallsRecord } from '@/components/track/HeatCallsRecord'
import { ImbalanceCallsRecord } from '@/components/track/ImbalanceCallsRecord'
import { WhyThisForecast } from '@/components/track/WhyThisForecast'
import { Yardstick } from '@/components/track/Yardstick'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'

export const Route = createFileRoute('/track-record')({
  // ?desk=battery opens the paper battery, ?desk=gas the US gas storage record, ?desk=calls the hub's
  // own calls; anything else is the power price one
  validateSearch: deskSearch,
  component: TrackRecordPage,
})

const STALE = 15 * 60 * 1000
const EUR = ' €/MWh'

function TrackRecordPage() {
  const { desk } = Route.useSearch()
  const navigate = useNavigate({ from: '/track-record' })
  return (
    <div className="p-4 h-full overflow-y-auto">
      <div className="max-w-6xl mx-auto space-y-4">
        <h1 className="text-xl font-semibold">Forecast desk · track record</h1>
        <Tabs
          value={desk ?? 'power'}
          onValueChange={(v) =>
            navigate({ search: deskSearch({ desk: v }), replace: true })
          }
        >
          <TabsList className="h-auto max-w-full flex-wrap justify-start">
            <TabsTrigger value="power">German power price</TabsTrigger>
            <TabsTrigger value="battery">Paper battery</TabsTrigger>
            <TabsTrigger value="gas">US gas storage</TabsTrigger>
            <TabsTrigger value="calls">Hub calls</TabsTrigger>
          </TabsList>
          <TabsContent value="battery" className="mt-4">
            <div className="space-y-10">
              <BatteryRecord />
              <ReserveRecord />
            </div>
          </TabsContent>
          <TabsContent value="calls" className="mt-4">
            <div className="space-y-10">
              <HubCallsRecord />
              <ImbalanceCallsRecord />
              <HeatCallsRecord />
            </div>
          </TabsContent>
          <TabsContent value="power" className="mt-4">
            <PowerPriceRecord />
          </TabsContent>
          <TabsContent value="gas" className="mt-4">
            <GasStorageRecord />
          </TabsContent>
        </Tabs>
      </div>
    </div>
  )
}

function PowerPriceRecord() {
  const summary = useQuery({ queryKey: ['track-record', 'summary'], queryFn: api.trackRecordSummary, staleTime: STALE })
  const latest = useQuery({ queryKey: ['track-record', 'latest'], queryFn: api.trackRecordLatest, staleTime: STALE })
  const days = useQuery({
    queryKey: ['track-record', 'days', null, 30],
    queryFn: () => api.trackRecordDays(null, 30),
    staleTime: STALE,
  })
  const s = summary.data

  return (
    <div className="space-y-4">
      <header className="space-y-1">
        <p className="text-sm text-muted-foreground max-w-3xl">
          Probabilistic day-ahead price forecasts for Germany-Luxembourg, hour by hour, issued the
          morning before the auction and logged before the price exists. The live record below
          only counts forecasts logged in advance; the backtest is shown beside it, labelled, and
          never mixed into it.
        </p>
        {s && (
          <p className="text-xs text-muted-foreground" data-testid="live-status">
            {liveLabel(s)}
            {s.n_pending > 0 && ` · ${s.n_pending} waiting for their auction`}
            {s.built_at && ` · table built ${s.built_at.slice(0, 16).replace('T', ' ')} UTC`}
          </p>
        )}
        <p className="text-sm">
          <a href="https://priorlabs.ai" target="_blank" rel="noreferrer" className="underline underline-offset-2">
            {TABPFN_NOTICE}
          </a>
        </p>
      </header>

      {summary.isLoading && <p className="text-sm text-muted-foreground">Loading the track record...</p>}
      {summary.error && <p className="text-sm text-destructive">Could not load the track record: {String(summary.error)}</p>}
      {s?.build_error && (
        <p className="text-sm text-destructive border border-destructive/40 rounded-md p-3" role="alert">
          The last refresh could not build the track record ({s.build_error}). An empty table below
          does not mean that no forecast was issued.
        </p>
      )}

      {s && (
        <>
          <LatestForecast
            models={latest.data?.models ?? []}
            loading={latest.isLoading}
            error={latest.error}
          />
          <WhyThisForecast />
          <MetricsTable s={s} />
          <Yardstick />
          <Evidence s={s} />
          <CumulativeCrps s={s} />
          <BacktestYears s={s} />
          <RecentDays days={days.data?.days ?? []} total={days.data?.total ?? 0} loading={days.isLoading} />
          <Methods s={s} />
        </>
      )}
    </div>
  )
}

// ---------------------------------------------------------------- latest forecast

function LatestForecast({
  models,
  loading,
  error,
}: {
  models: TrackRecordLatestModel[]
  loading: boolean
  error: unknown
}) {
  const [pick, setPick] = useState<string | null>(null)
  const { featured, others } = useMemo(() => groupLatest(models), [models])
  const current = [...featured, ...others].find((m) => m.model === pick) ?? featured[0] ?? others[0]
  const rows = useMemo(() => (current ? fanRows(current.hours) : []), [current])
  const hit = current ? fanHitRate(current.hours) : null

  return (
    <Card>
      <CardHeader>
        <CardTitle>Latest issued forecast</CardTitle>
        <CardDescription>
          {current
            ? `Delivery day ${current.delivery_day}, issued ${current.issued_at.slice(0, 16).replace('T', ' ')} UTC. Shaded: p25-p75 and p10-p90.`
            : 'The most recent forecast of each model, hour by hour, with the realised price once the auction is public.'}
        </CardDescription>
      </CardHeader>
      <CardContent>
        {loading && <p className="text-sm text-muted-foreground">Loading...</p>}
        {!!error && <p className="text-sm text-destructive">Could not load the latest forecast.</p>}
        {!loading && !error && !current && (
          <p className="text-sm text-muted-foreground max-w-3xl" data-testid="latest-empty">
            No forecast has been issued yet. The desk logs its first one at 09:35 Berlin the day
            before a delivery day; it appears here at once, as a fan with no realised price, and
            is scored after the 12:00 auction result is public. Until then the backtest
            below is the only evidence, and it is reconstructed, not live.
          </p>
        )}
        {current && (
          <div className="space-y-3">
            <div className="flex flex-wrap items-center gap-1">
              {featured.map((m) => (
                <Button key={m.model} size="sm" className="h-auto min-h-8 whitespace-normal text-left" variant={m.model === current.model ? 'default' : 'outline'} onClick={() => setPick(m.model)}>
                  {modelLabel(m.model)}
                </Button>
              ))}
              {others.length > 0 && (
                <select
                  aria-label="Other models"
                  className="h-8 max-w-full rounded-md border border-border bg-background px-2 text-sm text-foreground"
                  value={others.some((m) => m.model === current.model) ? current.model : ''}
                  onChange={(e) => setPick(e.target.value || null)}
                >
                  <option value="">Other models ({others.length})</option>
                  {others.map((m) => (
                    <option key={m.model} value={m.model}>{modelLabel(m.model)}</option>
                  ))}
                </select>
              )}
            </div>
            <div className="h-80">
              <ResponsiveContainer width="100%" height="100%">
                <ComposedChart data={rows} margin={{ top: 5, right: 10, bottom: 0, left: -10 }}>
                  <CartesianGrid stroke={CHART.grid} strokeDasharray="3 3" />
                  <XAxis dataKey="hour" stroke={CHART.axisLine} tick={{ fill: CHART.axisText, fontSize: 11 }} interval={2} />
                  <YAxis stroke={CHART.axisLine} tick={{ fill: CHART.axisText, fontSize: 11 }} domain={['auto', 'auto']} />
                  <Tooltip {...TOOLTIP_STYLE} labelFormatter={(l) => `${l} Berlin`} formatter={fanTooltip} />
                  <Legend wrapperStyle={{ fontSize: 12 }} />
                  <Area type="monotone" dataKey="band80" name="p10-p90" stroke="none" fill={SERIES.blue} fillOpacity={0.15} isAnimationActive={false} />
                  <Area type="monotone" dataKey="band50" name="p25-p75" stroke="none" fill={SERIES.blue} fillOpacity={0.3} isAnimationActive={false} />
                  <Line type="monotone" dataKey="p50" name="Median" stroke={SERIES.blue} dot={false} strokeWidth={2} isAnimationActive={false} />
                  <Line type="monotone" dataKey="actual" name="Realised" stroke={SERIES.amber} dot={{ r: 2 }} strokeWidth={2} connectNulls={false} isAnimationActive={false} />
                </ComposedChart>
              </ResponsiveContainer>
            </div>
            <p className="text-xs text-muted-foreground">
              {current.status === 'pending' && 'Waiting for the auction result: no realised price yet.'}
              {current.status === 'scored' &&
                `Scored. ${hit == null ? '' : `${fmtPct(hit * 100, 0)} of the 24 hours fell inside p10-p90 (80 % expected over many days).`}`}
              {current.status === 'no_observation' && 'The realised prices never arrived for this day, so it is excluded from every metric.'}
              {current.status === 'unscorable' && 'This row could not be scored and is excluded from every metric.'}
              {current.load_source && ` ${LOAD_BACKUP_NOTE}`}
              {' '}{MODEL_INFO[current.model]?.desc}
            </p>
          </div>
        )}
      </CardContent>
    </Card>
  )
}

function fanTooltip(v: unknown): string {
  if (Array.isArray(v)) return `${fmt(v[0] as number, 1)} to ${fmt(v[1] as number, 1)}${EUR}`
  return typeof v === 'number' ? fmt(v, 1, EUR) : '--'
}

// ---------------------------------------------------------------- metrics, live next to backtest

const METRIC_COLS: { key: 'crps' | 'pinball' | 'mae' | 'bias' | 'cov80' | 'cov90'; label: string; cov?: boolean }[] = [
  { key: 'crps', label: 'CRPS' },
  { key: 'pinball', label: 'Pinball' },
  { key: 'mae', label: 'MAE' },
  { key: 'bias', label: 'Bias' },
  { key: 'cov80', label: 'Cov 80', cov: true },
  { key: 'cov90', label: 'Cov 90', cov: true },
]
/** Shown for the backtest only: a few live days hold too few extreme hours to score the tails. */
const TAIL_COLS: { key: 'scarcity' | 'below_zero'; label: string }[] = [
  { key: 'scarcity', label: 'Scarcity' },
  { key: 'below_zero', label: 'Below 0' },
]

function MetricsTable({ s }: { s: TrackRecordSummary }) {
  const rows = useMemo(() => metricRows(s), [s])
  const nCols = METRIC_COLS.length + 2
  return (
    <Card>
      <CardHeader>
        <CardTitle>Accuracy per model: live next to the backtest</CardTitle>
        <CardDescription>
          CRPS, pinball, MAE (of the median) and bias in €/MWh, hours pooled; lower is better.
          Coverage is the share of hours inside the central 80 % and 90 % interval and should sit
          near its level. The last column is the mean CRPS difference to the naive baseline on days
          both logged, with a Diebold-Mariano test once {s.min_paired_days} days are paired. Scarcity and
          Below 0 are the share of the CRPS that comes from prices above {s.scarcity_multiple} times the
          cost of gas power, and from prices below zero. Each row covers its own days, so compare tail
          scores only between rows with the same number of days.
        </CardDescription>
      </CardHeader>
      <CardContent className="overflow-x-auto">
        <table className="w-full text-sm" data-testid="metrics-table">
          <thead>
            <tr className="text-xs text-muted-foreground">
              <th rowSpan={2} className="text-left font-normal pr-4 align-bottom">Model</th>
              <th colSpan={nCols} className="text-left font-medium text-foreground pb-1 border-l border-border pl-2">
                {liveLabel(s)}
              </th>
              <th colSpan={nCols + TAIL_COLS.length} className="text-left font-medium text-foreground pb-1 border-l border-border pl-2">
                {backtestLabel(s.backtest)}
              </th>
            </tr>
            <tr className="text-xs text-muted-foreground border-b border-border">
              <ColumnHeads first />
              <ColumnHeads first tails />
            </tr>
          </thead>
          <tbody className="font-mono">
            {rows.map(({ model, live, backtest }) => (
              <tr key={model} className="border-b border-border/50">
                <td className="py-1.5 pr-4 font-sans">
                  <span className="inline-block w-2 h-2 rounded-full mr-2" style={{ background: MODEL_COLORS[model] }} />
                  {modelLabel(model)}
                </td>
                <td className="py-1.5 px-2 text-right border-l border-border">{live?.n_scored ?? 0}</td>
                {METRIC_COLS.map((c) => (
                  <td key={c.key} className="py-1.5 px-2 text-right">
                    {c.cov ? fmtCov(live?.[c.key]) : fmt(live?.[c.key], 1)}
                  </td>
                ))}
                <td className="py-1.5 px-2 text-left font-sans text-xs">
                  {live ? pairedText(live, s.min_paired_days) : model === s.baseline ? 'baseline' : `n too small (0 of ${s.min_paired_days} paired days)`}
                </td>
                <td className="py-1.5 px-2 text-right border-l border-border">{backtest?.n_days ?? '--'}</td>
                {METRIC_COLS.map((c) => (
                  <td key={c.key} className="py-1.5 px-2 text-right">
                    {c.cov ? fmtCov(backtest?.[c.key]) : fmt(backtest?.[c.key], 1)}
                  </td>
                ))}
                {TAIL_COLS.map((c) => (
                  <td key={c.key} className="py-1.5 px-2 text-right">{fmt(backtest?.[c.key], 2)}</td>
                ))}
                <td className="py-1.5 px-2 text-left font-sans text-xs">
                  {backtest ? backtestPairedText(backtest, model === s.baseline) : '--'}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {s.n_scored === 0 && (
          <p className="text-xs text-muted-foreground mt-3" data-testid="metrics-empty">
            No day has been scored live yet, so the live columns are empty. They fill in as the
            desk's forecasts meet their realised prices; nothing is estimated in the meantime.
          </p>
        )}
        {s.backtest_run_id && (
          <p className="text-xs text-muted-foreground mt-3">
            Backtest run <span className="font-mono">{s.backtest_run_id}</span>, code hash{' '}
            <span className="font-mono">{s.backtest_code_hash}</span>. Reconstructed walk-forward with
            the information available at 09:30 each day; a stored reference, not a record.
          </p>
        )}
      </CardContent>
    </Card>
  )
}

function ColumnHeads({ first, tails }: { first?: boolean; tails?: boolean }) {
  return (
    <>
      <th className={cn('px-2 py-1 text-right font-normal', first && 'border-l border-border')}>Days</th>
      {METRIC_COLS.map((c) => (
        <th key={c.key} className="px-2 py-1 text-right font-normal">{c.label}</th>
      ))}
      {tails &&
        TAIL_COLS.map((c) => (
          <th key={c.key} className="px-2 py-1 text-right font-normal whitespace-nowrap">{c.label}</th>
        ))}
      <th className="px-2 py-1 text-left font-normal">CRPS vs naive</th>
    </>
  )
}

// ---------------------------------------------------------------- live evidence

function Evidence({ s }: { s: TrackRecordSummary }) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>Live evidence so far</CardTitle>
        <CardDescription>
          The evidence value starts at 1, rises on days the first model scores better and falls on days
          it scores worse. If that model were never expected to be better, the value would have at most
          a 5 % chance of ever reaching {EVIDENCE_LEVEL}, however often one looks: unlike a p-value, it
          can be read every day. Below {EVIDENCE_LEVEL} means too little evidence, not that the models
          are equal.
        </CardDescription>
      </CardHeader>
      <CardContent className="overflow-x-auto">
        {s.evidence.length === 0 ? (
          <p className="text-sm text-muted-foreground" data-testid="evidence-empty">
            It starts with the first day on which both models of a comparison are scored.
          </p>
        ) : (
          <table className="w-full text-sm" data-testid="evidence-table">
            <thead>
              <tr className="text-xs text-muted-foreground border-b border-border">
                <th className="text-left font-normal py-1 pr-3">Is this model better</th>
                <th className="text-left font-normal pr-3">than this one?</th>
                <th className="text-right font-normal px-2">Days</th>
                <th className="text-right font-normal px-2">CRPS difference</th>
                <th className="text-right font-normal px-2">Evidence value</th>
                <th className="text-left font-normal px-2">Reading</th>
              </tr>
            </thead>
            <tbody className="font-mono">
              {s.evidence.map((e) => (
                <tr key={`${e.model}-${e.reference}`} className="border-b border-border/50">
                  <td className="py-1.5 pr-3 font-sans">{modelLabel(e.model)}</td>
                  <td className="pr-3 font-sans">{modelLabel(e.reference)}</td>
                  <td className="px-2 text-right">{e.n_days}</td>
                  <td className="px-2 text-right">{e.crps_diff > 0 ? '+' : ''}{fmt(e.crps_diff, 2)}</td>
                  <td className="px-2 text-right whitespace-nowrap">{fmtEvalue(e.evalue)} of {EVIDENCE_LEVEL}</td>
                  <td className="px-2 font-sans text-xs">{evidenceText(e)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </CardContent>
    </Card>
  )
}

// ---------------------------------------------------------------- cumulative CRPS

function CumulativeCrps({ s }: { s: TrackRecordSummary }) {
  const rows = useMemo(() => cumulativeCrps(s.paired_crps), [s.paired_crps])
  const models = useMemo(
    () => orderByModels([...new Set(s.paired_crps.map((p) => p.model))].map((model) => ({ model })), s.models).map((r) => r.model),
    [s.paired_crps, s.models],
  )
  return (
    <Card>
      <CardHeader>
        <CardTitle>Cumulative CRPS difference to the naive baseline</CardTitle>
        <CardDescription>
          Per delivery day, a model's CRPS minus the naive D-1 CRPS on the same day, summed from the
          first day. A falling line is a model beating the baseline; a gap means the model did not
          forecast that day.
        </CardDescription>
      </CardHeader>
      <CardContent className={rows.length ? 'h-72' : undefined}>
        {rows.length === 0 ? (
          <p className="text-sm text-muted-foreground max-w-3xl" data-testid="cumulative-empty">
            Nothing to draw yet: the line needs days on which a model and the naive baseline were
            both scored. It starts with the first scored day; the significance test appears at{' '}
            {s.min_paired_days} paired days.
          </p>
        ) : (
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={rows} margin={{ top: 5, right: 10, bottom: 0, left: -10 }}>
              <CartesianGrid stroke={CHART.grid} strokeDasharray="3 3" />
              <XAxis dataKey="day" stroke={CHART.axisLine} tick={{ fill: CHART.axisText, fontSize: 11 }} minTickGap={24} />
              <YAxis stroke={CHART.axisLine} tick={{ fill: CHART.axisText, fontSize: 11 }} />
              <Tooltip {...TOOLTIP_STYLE} formatter={(v) => (typeof v === 'number' ? fmt(v, 1, EUR) : '--')} />
              <Legend wrapperStyle={{ fontSize: 12 }} />
              <ReferenceLine y={0} stroke={CHART.axisLine} strokeDasharray="4 3" />
              {models.map((m) => (
                <Line key={m} type="linear" dataKey={m} name={modelLabel(m)} stroke={MODEL_COLORS[m] ?? SERIES.violet} dot={rows.length < 40} strokeWidth={2} connectNulls={false} isAnimationActive={false} />
              ))}
            </LineChart>
          </ResponsiveContainer>
        )}
      </CardContent>
    </Card>
  )
}

// ---------------------------------------------------------------- backtest per year

function BacktestYears({ s }: { s: TrackRecordSummary }) {
  const years = useMemo(() => [...new Set(s.backtest_years.map((r) => r.scope))].sort().reverse(), [s.backtest_years])
  if (!years.length) return null
  return (
    <Card>
      <CardHeader>
        <CardTitle>Backtest by delivery year</CardTitle>
        <CardDescription>
          The same stored run, split by year ({backtestLabel(s.backtest)}). Reference only. A year with
          fewer than {s.min_paired_days} paired days carries no significance test.
        </CardDescription>
      </CardHeader>
      <CardContent className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="text-xs text-muted-foreground border-b border-border">
              <th className="text-left font-normal pr-3 py-1">Year</th>
              <th className="text-left font-normal pr-3">Model</th>
              <th className="text-right font-normal px-2">Days</th>
              <th className="text-right font-normal px-2">CRPS</th>
              <th className="text-right font-normal px-2">MAE</th>
              <th className="text-right font-normal px-2">Bias</th>
              <th className="text-right font-normal px-2">Cov 90</th>
              <th className="text-left font-normal px-2">CRPS vs naive</th>
            </tr>
          </thead>
          <tbody className="font-mono">
            {years.flatMap((y) =>
              orderByModels(s.backtest_years.filter((r: TrackRecordBacktest) => r.scope === y), s.models).map((r, i) => (
                <tr key={`${y}-${r.model}`} className={cn('border-b border-border/50', i === 0 && 'border-t border-border')}>
                  <td className="py-1 pr-3">{i === 0 ? y : ''}</td>
                  <td className="pr-3 font-sans">{modelLabel(r.model)}</td>
                  <td className="px-2 text-right">{r.n_days}</td>
                  <td className="px-2 text-right">{fmt(r.crps, 1)}</td>
                  <td className="px-2 text-right">{fmt(r.mae, 1)}</td>
                  <td className="px-2 text-right">{fmt(r.bias, 1)}</td>
                  <td className="px-2 text-right">{fmtCov(r.cov90)}</td>
                  <td className="px-2 font-sans text-xs">{backtestPairedText(r, r.model === s.baseline)}</td>
                </tr>
              )),
            )}
          </tbody>
        </table>
      </CardContent>
    </Card>
  )
}

// ---------------------------------------------------------------- ledger rows

const STATUS_TEXT: Record<string, string> = {
  pending: 'waiting for the auction',
  scored: 'scored',
  no_observation: 'prices never arrived',
  unscorable: 'could not be scored',
}

function RecentDays({ days, total, loading }: { days: { ledger_id: number; model: string; delivery_day: string; issued_at: string; status: string; crps: number | null; mae: number | null; bias: number | null }[]; total: number; loading: boolean }) {
  const shown = days.filter(isDescribed)
  return (
    <Card>
      <CardHeader>
        <CardTitle>Ledger</CardTitle>
        <CardDescription>
          Newest delivery day first
          {total > days.length ? `, from the latest ${days.length} of ${total} forecasts logged` : ''}.
          {days.length > shown.length &&
            ` ${days.length - shown.length} of these come from trial models this page does not describe yet, and are left out.`}
        </CardDescription>
      </CardHeader>
      <CardContent className="overflow-x-auto">
        {!loading && days.length === 0 ? (
          <p className="text-sm text-muted-foreground" data-testid="ledger-empty">
            The ledger holds no forecast yet.
          </p>
        ) : (
          <table className="w-full text-sm">
            <thead>
              <tr className="text-xs text-muted-foreground border-b border-border">
                <th className="text-left font-normal py-1 pr-3">Delivery day</th>
                <th className="text-left font-normal pr-3">Model</th>
                <th className="text-left font-normal pr-3">Issued (UTC)</th>
                <th className="text-left font-normal pr-3">Status</th>
                <th className="text-right font-normal px-2">CRPS</th>
                <th className="text-right font-normal px-2">MAE</th>
                <th className="text-right font-normal px-2">Bias</th>
              </tr>
            </thead>
            <tbody className="font-mono">
              {shown.map((d) => (
                <tr key={d.ledger_id} className="border-b border-border/50">
                  <td className="py-1 pr-3">{d.delivery_day}</td>
                  <td className="pr-3 font-sans">{modelLabel(d.model)}</td>
                  <td className="pr-3">{d.issued_at.slice(0, 16).replace('T', ' ')}</td>
                  <td className="pr-3 font-sans text-xs">{STATUS_TEXT[d.status] ?? d.status}</td>
                  <td className="px-2 text-right">{fmt(d.crps, 1)}</td>
                  <td className="px-2 text-right">{fmt(d.mae, 1)}</td>
                  <td className="px-2 text-right">{fmt(d.bias, 1)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </CardContent>
    </Card>
  )
}

// ---------------------------------------------------------------- methods

function Methods({ s }: { s: TrackRecordSummary }) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>How this record is made</CardTitle>
      </CardHeader>
      <CardContent className="text-sm text-muted-foreground space-y-2 max-w-4xl">
        <p>
          <span className="text-foreground">Issue.</span> Each delivery day D+1 is forecast on D-1 at
          09:35 Berlin, before the 12:00 auction, as 21 quantiles for each of its 23 to 25 hours.
          The four models share one construction: a point forecast plus an empirical error
          distribution per block of hours.
        </p>
        <p>
          <span className="text-foreground">Ledger.</span> Forecasts are logged insert-only in the
          <span className="font-mono"> forecast_ledger</span> table, under a database trigger that refuses
          edits, deletes and back-dated rows. Once the auction result is public each row receives
          its outcome exactly once; every score on this page is derived from the stored forecast
          and outcome, never stored. A day whose prices never arrive is excluded and counted.
        </p>
        <p>
          <span className="text-foreground">Scores.</span> CRPS and pinball loss average the quantile
          loss over hours; the comparison with the naive baseline is a Diebold-Mariano test on the
          daily CRPS difference, run only on days both models logged and not before {s.min_paired_days} such days.
        </p>
        <p>
          <span className="text-foreground">Tail scores.</span> Scoring a model only on the hours that
          turned out expensive is misleading: it punishes even a perfect forecast and rewards one that
          is always high. Scarcity and Below 0 score every hour instead, counting only the part of the
          price beyond a threshold known when the forecast was issued: {s.scarcity_multiple} times the
          cost of power from gas (fuel and carbon at the latest close before the issue), and zero.
        </p>
        <p>
          <span className="text-foreground">What is known before the auction.</span> ENTSO-E's
          forecasts for the delivery day are first seen at about 10:30 Berlin for load and 18:30 for
          wind and solar (measured from 2026-12-11), so the {modelLabel('fund_d1fc')} model is a
          backtest-only upper bound and is never issued. The {modelLabel('fund_wx')} model replaces it:
          its wind and solar come from weather forecasts whose model run was already published at the
          10:50 issue, and its load is ENTSO-E's as first seen.
        </p>
        <p data-testid="correction-note">
          <span className="text-foreground">Correction, 2026-12-13.</span> Until that day every
          weather model read the sunshine of the hour before: the weather service stamps radiation at
          the end of its hour and the desk took it for the start. Corrected, with wind and temperature
          now averaged over the hour, the error of the desk's solar estimate falls from 2.60 to 1.15 GW.
          The price forecasts had largely learned the offset: the headline blend's backtest CRPS goes
          from 11.50 to 11.41 on the same 596 days, not significant (p = 0.21), and its score on prices
          below zero gets slightly worse (0.73 to 0.77). The weather models' forecasts for delivery on
          13 December were issued before the correction and stay in the record as they were; those
          from 14 December use the corrected input. Backtest figures on this page are the corrected ones.
        </p>
        <p>
          <span className="text-foreground">Backtest.</span> A reconstruction on past data with the
          same code, issue clock and information rules. It is a reference for what to expect, not a
          record: it was produced after the fact, with the author knowing the period.
        </p>
      </CardContent>
    </Card>
  )
}
