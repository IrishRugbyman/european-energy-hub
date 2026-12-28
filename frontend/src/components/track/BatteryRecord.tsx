import { useQuery } from '@tanstack/react-query'
import { CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { api, type BatteryRecordResponse } from '@/lib/api'
import {
  STRATEGY_INFO,
  batteryStatus,
  cumulativeGap,
  fmtEur,
  gapText,
  pairOutcome,
  strategyLabel,
  strategyRows,
  type GapPoint,
} from '@/lib/batteryRecord'
import { CHART, SERIES, TOOLTIP_STYLE } from '@/lib/pricingTheme'
import { cn } from '@/lib/utils'

const pct = (x: number | null | undefined) => (x == null ? '-' : `${(x * 100).toFixed(1)}%`)

/** The desk's paper battery: bids logged before the German day-ahead auction, settled on its prices. */
export function BatteryRecord() {
  const q = useQuery({ queryKey: ['track-record', 'battery'], queryFn: api.trackRecordBattery, staleTime: 15 * 60 * 1000 })
  if (q.isLoading) return <p className="text-sm text-muted-foreground">Loading the battery record...</p>
  if (q.error || !q.data) return <p className="text-sm text-destructive">Could not load the battery record: {String(q.error)}</p>
  const r = q.data
  const live = cumulativeGap(r.curve, 'live')
  const backtest = cumulativeGap(r.curve, 'backtest')
  return (
    <section className="space-y-4" aria-labelledby="battery-title">
      <div className="space-y-1">
        <h2 id="battery-title" className="text-lg font-semibold">What the price forecast earns on a battery</h2>
        <p className="text-sm text-muted-foreground max-w-3xl">
          Each morning the desk's German price forecast picks when a 1 MW / 2 MWh battery would buy and sell. The bids are logged before the
          auction closes at noon and settled on its prices. It is a paper battery: nothing is traded.
        </p>
        <p className="text-sm max-w-3xl">
          Almost any battery earns money, so the result is the gap to a battery that bids on last week's average prices. The verdict is read
          once, after {r.verdict_days} settled days.
        </p>
        <p className="text-xs text-muted-foreground" data-testid="battery-status">{batteryStatus(r)}</p>
      </div>
      {r.build_error && (
        <p className="text-sm text-destructive border border-destructive/40 rounded-md p-3" role="alert">
          The last refresh could not build this record ({r.build_error}). An empty table below does not mean that no bid was logged.
        </p>
      )}
      <LatestBids r={r} />
      <Scores r={r} />
      {live.length > 1 && (
        <GapChart title="Live: running gain over the 7-day average" note="Euros per MW, from the first logged day." data={live} testId="battery-live-chart" />
      )}
      {backtest.length > 1 && (
        <GapChart
          title="Backtest: running gain over the 7-day average"
          note={`Not part of the live record. ${backtest.length} days, ${backtest[0].day} to ${backtest[backtest.length - 1].day}. The forecast model was chosen on these same days.`}
          data={backtest}
          testId="battery-backtest-chart"
          dashed
        />
      )}
      <RecentDays r={r} />
      <p className="text-xs text-muted-foreground max-w-3xl">
        Up to three buy and sell pairs a day. A pair fills whole or not at all, only when the prices cover €28 of wear per MWh sold and €0.10
        of fees per MWh traded, so no strategy can lose on a day. 85% of the energy bought is sold. The price of the battery, grid fees,
        taxes and profitable pairs that a real auction may reject are not counted.
        {r.backtest_run_id && ` Backtest run ${r.backtest_run_id}.`}
      </p>
    </section>
  )
}

function LatestBids({ r }: { r: BatteryRecordResponse }) {
  if (!r.latest_day) return null
  const status = r.recent.find((d) => d.day === r.latest_day)?.status
  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-base">Bids for {r.latest_day}</CardTitle>
        <CardDescription>
          Hours in German time, per MW. {status === 'settled' ? 'Settled on the auction prices, after wear and fees.' : 'Waiting for the auction prices.'}
        </CardDescription>
      </CardHeader>
      <CardContent className="grid gap-4 sm:grid-cols-2" data-testid="battery-latest">
        {[r.headline, r.opponent].map((s) => {
          const pairs = r.latest_pairs.filter((p) => p.strategy === s)
          return (
            <div key={s}>
              <h3 className="text-sm font-medium mb-1">{strategyLabel(s)}</h3>
              {pairs.length === 0 && <p className="text-sm text-muted-foreground">No pair worth bidding.</p>}
              <ul className="text-sm space-y-1">
                {pairs.map((p) => (
                  <li key={`${p.buy_hour}-${p.sell_hour}`} className="flex justify-between gap-3 border-t border-border pt-1 tabular-nums">
                    <span>
                      Buy {p.buy_hour}, sell {p.sell_hour}
                    </span>
                    <span className={cn(p.filled ? 'text-emerald-400' : 'text-muted-foreground')}>{pairOutcome(p)}</span>
                  </li>
                ))}
              </ul>
            </div>
          )
        })}
      </CardContent>
    </Card>
  )
}

function Scores({ r }: { r: BatteryRecordResponse }) {
  const backtest = r.scores.find((s) => s.source === 'backtest')
  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-base">Euros per MW and day, live and backtest</CardTitle>
        <CardDescription>
          Gain is against the 7-day average with three pairs, on the same days, with a 95% interval from {r.min_paired_days} days on. Share is
          of what the same battery earns when it knows the prices.
        </CardDescription>
      </CardHeader>
      <CardContent className="overflow-x-auto">
        <table className="w-full text-sm" data-testid="battery-scores">
          <thead className="text-left text-xs text-muted-foreground">
            <tr>
              <th />
              <th colSpan={3} className="font-medium">Live, {r.n_settled} days</th>
              <th colSpan={3} className="font-medium">Backtest, {backtest?.n_days ?? 0} days</th>
            </tr>
            <tr>
              <th className="py-1 pr-3">Bids chosen from</th>
              <th className="pr-3">Profit</th>
              <th className="pr-3">Gain</th>
              <th className="pr-3">Share</th>
              <th className="pr-3">Profit</th>
              <th className="pr-3">Gain</th>
              <th>Share</th>
            </tr>
          </thead>
          <tbody>
            {strategyRows(r).map((row) => (
              <tr key={row.strategy} className={cn('border-t border-border tabular-nums', row.strategy === r.headline && 'font-medium')}>
                <td className="py-1 pr-3 min-w-44" title={STRATEGY_INFO[row.strategy]?.desc}>{strategyLabel(row.strategy)}</td>
                {[row.live, row.backtest].map((s, i) => [
                  <td key={`${i}p`} className="pr-3">{fmtEur(s?.eur_day, 1)}</td>,
                  <td key={`${i}g`} className="pr-3 whitespace-nowrap">{gapText(s, row.strategy === r.opponent)}</td>,
                  <td key={`${i}s`} className="pr-3">{pct(s?.perfect_share)}</td>,
                ])}
              </tr>
            ))}
          </tbody>
        </table>
      </CardContent>
    </Card>
  )
}

function GapChart({ title, note, data, testId, dashed }: { title: string; note: string; data: GapPoint[]; testId: string; dashed?: boolean }) {
  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-base">{title}</CardTitle>
        <CardDescription>{note}</CardDescription>
      </CardHeader>
      <CardContent className="h-64" data-testid={testId}>
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={data} margin={{ top: 5, right: 12, bottom: 0, left: 0 }}>
            <CartesianGrid stroke={CHART.grid} strokeDasharray="3 3" />
            <XAxis dataKey="day" tick={{ fill: CHART.axisText, fontSize: 11 }} minTickGap={40} />
            <YAxis tick={{ fill: CHART.axisText, fontSize: 11 }} width={64} tickFormatter={(v: number) => fmtEur(v)} />
            <ReferenceLine y={0} stroke={CHART.axisLine} />
            <Tooltip {...TOOLTIP_STYLE} formatter={(v) => [fmtEur(Number(v)), 'Gain so far']} />
            <Line dataKey="gap" stroke={dashed ? SERIES.amber : SERIES.green} strokeWidth={2} dot={false} isAnimationActive={false} />
          </LineChart>
        </ResponsiveContainer>
      </CardContent>
    </Card>
  )
}

function RecentDays({ r }: { r: BatteryRecordResponse }) {
  const days = [...new Set(r.recent.map((d) => d.day))]
  if (!days.length) return null
  const cell = (day: string, s: string) => r.recent.find((d) => d.day === day && d.strategy === s)
  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-base">Logged days</CardTitle>
        <CardDescription>Newest first, euros per MW. Logged is when the bids were written, before the auction.</CardDescription>
      </CardHeader>
      <CardContent className="overflow-x-auto">
        <table className="w-full text-sm" data-testid="battery-recent">
          <thead>
            <tr className="text-left text-xs text-muted-foreground">
              <th className="py-1 pr-3">Day</th>
              <th className="pr-3">Logged (UTC)</th>
              <th className="pr-3">Forecast</th>
              <th className="pr-3">7-day average</th>
              <th className="pr-3">Prices known</th>
              <th>Pairs filled</th>
            </tr>
          </thead>
          <tbody>
            {days.map((day) => {
              const main = cell(day, r.headline)
              const waiting = main?.status === 'pending' ? 'waiting' : 'no prices'
              return (
                <tr key={day} className="border-t border-border tabular-nums whitespace-nowrap">
                  <td className="py-1 pr-3">{day}</td>
                  <td className="pr-3">{main?.issued_at.slice(0, 16).replace('T', ' ')}</td>
                  <td className="pr-3">{main?.status === 'settled' ? fmtEur(main.eur, 1) : waiting}</td>
                  <td className="pr-3">{fmtEur(cell(day, r.opponent)?.eur, 1)}</td>
                  <td className="pr-3">{fmtEur(main?.perfect_eur, 1)}</td>
                  <td>{main ? `${main.n_filled ?? '-'} of ${main.n_bid}` : '-'}</td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </CardContent>
    </Card>
  )
}
