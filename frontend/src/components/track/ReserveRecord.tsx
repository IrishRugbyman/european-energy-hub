import { useQuery } from '@tanstack/react-query'
import { CartesianGrid, Legend, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { api, type ReserveRecordResponse, type ReserveStrategy } from '@/lib/api'
import { fmtEur } from '@/lib/batteryRecord'
import { BLOCKS, RESERVE_INFO, blockLabel, energyRows, energyStatus, energyTotal, reserveGapText, reserveGaps, reserveStatus, type ReserveGapPoint } from '@/lib/reserveRecord'
import { CHART, SERIES, TOOLTIP_STYLE } from '@/lib/pricingTheme'

const label = (s: ReserveStrategy) => RESERVE_INFO[s].label

/** The same paper battery, free to sell reserve to the grid operators instead of trading day-ahead. */
export function ReserveRecord() {
  const q = useQuery({ queryKey: ['track-record', 'battery-reserve'], queryFn: api.trackRecordReserve, staleTime: 15 * 60 * 1000 })
  if (q.isLoading) return <p className="text-sm text-muted-foreground">Loading the reserve record...</p>
  if (q.error || !q.data) return <p className="text-sm text-destructive">Could not load the reserve record: {String(q.error)}</p>
  const r = q.data
  const live = reserveGaps(r.curve, 'live')
  const backtest = reserveGaps(r.curve, 'backtest')
  return (
    <section className="space-y-4" aria-labelledby="reserve-title">
      <div className="space-y-1">
        <h2 id="reserve-title" className="text-lg font-semibold">The same battery, paid to stand ready</h2>
        <p className="text-sm text-muted-foreground max-w-3xl">
          Grid operators pay batteries to hold reserve in four-hour blocks: FCR, the fast one, and aFRR, the slower one. Three versions of the
          battery offer 0.8 MW each morning before 08:00. Nothing is really offered.
        </p>
        <p className="text-xs text-muted-foreground" data-testid="reserve-status">{reserveStatus(r)}</p>
      </div>
      {r.build_error && (
        <p className="text-sm text-destructive border border-destructive/40 rounded-md p-3" role="alert">
          The last refresh could not build this record ({r.build_error}). An empty table below does not mean that no offer was logged.
        </p>
      )}
      <LatestPlan r={r} />
      <Scores r={r} />
      {live.length > 1 && <GapChart title="Live: running gain over day-ahead only" note="Euros per MW." data={live} testId="reserve-live-chart" />}
      {backtest.length > 1 && (
        <GapChart
          title="Backtest: running gain over day-ahead only"
          note={`Not part of the live record. ${backtest.length} days, ${backtest[0].day} to ${backtest[backtest.length - 1].day}. aFRR prices fell over the period, and over the last 90 days only the gain of the price forecast is proven.`}
          data={backtest}
          testId="reserve-backtest-chart"
        />
      )}
      <RecentDays r={r} />
      <EnergySide r={r} />
      <p className="text-xs text-muted-foreground max-w-3xl">
        FCR is paid the published German price. An aFRR offer is paid its own price and wins when it is not above the price under which 95% of
        the accepted power lies. The strategy tables assume that aFRR is never called; the calls are counted on their own above. Our effect on prices, the pool's fee, missed deliveries and the battery
        itself are not counted. The verdict is read once: after {r.verdict_days} days, and after 180 for the price forecast and for the calls.
        {r.backtest_run_id && ` Backtest run ${r.backtest_run_id}.`}
      </p>
    </section>
  )
}

function LatestPlan({ r }: { r: ReserveRecordResponse }) {
  const plans = r.recent.filter((d) => d.day === r.latest_day && ['forecast_stack', 'stack'].includes(d.strategy))
  if (!plans.length) return null
  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-base">Offers for {r.latest_day}</CardTitle>
        <CardDescription>What each block is offered as, German time. An aFRR block that does not win goes back to day-ahead.</CardDescription>
      </CardHeader>
      <CardContent>
        <div className="space-y-4" data-testid="reserve-plan">
          {plans.map((p) => (
            <div key={p.strategy}>
              <h3 className="text-sm mb-1">{label(p.strategy)}</h3>
              <ul className="grid grid-cols-3 sm:grid-cols-6 gap-2 text-sm">
                {p.sold.map((x, i) => (
                  <li key={BLOCKS[i]} className="border border-border rounded-md p-2 tabular-nums">
                    <span className="block text-xs text-muted-foreground">from {BLOCKS[i]}:00</span>
                    {blockLabel(x)}
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </div>
      </CardContent>
    </Card>
  )
}

function Scores({ r }: { r: ReserveRecordResponse }) {
  const of = (source: string, s: ReserveStrategy) => r.scores.find((x) => x.source === source && x.strategy === s)
  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-base">Euros per MW and day, live and backtest</CardTitle>
        <CardDescription>
          On the days settled for all four. Gain is against day-ahead only, with a 95% interval from {r.min_paired_days} days on.
        </CardDescription>
      </CardHeader>
      <CardContent className="overflow-x-auto">
        <table className="w-full text-sm" data-testid="reserve-scores">
          <thead className="text-left text-xs text-muted-foreground">
            <tr>
              <th />
              <th colSpan={2} className="font-medium">Live, {of('live', 'stack')?.n_days ?? 0} days</th>
              <th colSpan={5} className="font-medium">Backtest, {of('backtest', 'stack')?.n_days ?? 0} days</th>
            </tr>
            <tr>
              <th className="py-1 pr-3">Strategy</th>
              <th className="pr-3">Profit</th>
              <th className="pr-3">Gain</th>
              <th className="pr-3">Profit</th>
              <th className="pr-3">Gain</th>
              <th className="pr-3">From FCR</th>
              <th className="pr-3">From aFRR</th>
              <th>From day-ahead</th>
            </tr>
          </thead>
          <tbody>
            {r.strategies.map((s) => {
              const [l, b] = [of('live', s), of('backtest', s)]
              return (
                <tr key={s} className="border-t border-border tabular-nums whitespace-nowrap">
                  <td className="py-1 pr-3" title={RESERVE_INFO[s].desc}>{label(s)}</td>
                  <td className="pr-3">{fmtEur(l?.eur_day)}</td>
                  <td className="pr-3">{reserveGapText(l, s === r.opponent)}</td>
                  <td className="pr-3">{fmtEur(b?.eur_day)}</td>
                  <td className="pr-3">{reserveGapText(b, s === r.opponent)}</td>
                  <td className="pr-3">{fmtEur(b?.fcr_day)}</td>
                  <td className="pr-3">{fmtEur(b?.afrr_day)}</td>
                  <td>{fmtEur(b?.pairs_day)}</td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </CardContent>
    </Card>
  )
}

function GapChart({ title, note, data, testId }: { title: string; note: string; data: ReserveGapPoint[]; testId: string }) {
  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-base">{title}</CardTitle>
        <CardDescription>{note}</CardDescription>
      </CardHeader>
      <CardContent className="h-72" data-testid={testId}>
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={data} margin={{ top: 5, right: 12, bottom: 0, left: 0 }}>
            <CartesianGrid stroke={CHART.grid} strokeDasharray="3 3" />
            <XAxis dataKey="day" tick={{ fill: CHART.axisText, fontSize: 11 }} minTickGap={40} />
            <YAxis tick={{ fill: CHART.axisText, fontSize: 11 }} width={64} tickFormatter={(v: number) => fmtEur(v)} />
            <ReferenceLine y={0} stroke={CHART.axisLine} />
            <Tooltip {...TOOLTIP_STYLE} formatter={(v, name) => [fmtEur(Number(v)), name]} />
            <Legend wrapperStyle={{ fontSize: 12 }} />
            <Line name={label('forecast_stack')} dataKey="forecast_stack" stroke={SERIES.blue} strokeWidth={2} dot={false} isAnimationActive={false} />
            <Line name={label('stack')} dataKey="stack" stroke={SERIES.green} strokeWidth={2} dot={false} isAnimationActive={false} />
            <Line name={label('fcr_all')} dataKey="fcr_all" stroke={SERIES.amber} strokeWidth={2} dot={false} isAnimationActive={false} />
          </LineChart>
        </ResponsiveContainer>
      </CardContent>
    </Card>
  )
}

/** What the price-forecast battery earns on top when its aFRR is called. */
function EnergySide({ r }: { r: ReserveRecordResponse }) {
  if (!r.energy.length) return null
  const rows = energyRows(r.energy)
  const live = energyTotal(r.energy, 'live')
  const data = live.length > 1 ? live : energyTotal(r.energy, 'backtest')
  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-base">On top: when the grid calls the battery</CardTitle>
        <CardDescription>
          A battery holding aFRR is also paid for the energy it delivers or absorbs, at the European price of every 4 seconds. This one asks for
          its refilling, losses and wear plus a margin, and its charge is followed every 15 minutes. It belongs to &quot;{label('forecast_stack')}&quot; and
          comes on top of its profit above.
        </CardDescription>
        <p className="text-xs text-muted-foreground" data-testid="energy-status">{energyStatus(r.energy, r.energy_verdict_days)}</p>
      </CardHeader>
      <CardContent className="space-y-4">
        <div className="overflow-x-auto">
          <table className="w-full text-sm" data-testid="energy-scores">
            <thead className="text-left text-xs text-muted-foreground">
              <tr>
                <th className="py-1 pr-3">Euros per MW and day</th>
                <th className="pr-3">Days</th>
                <th className="pr-3">Profit</th>
                <th className="pr-3">Paid for calls</th>
                <th className="pr-3">Refilling</th>
                <th className="pr-3">Wear and fees</th>
                <th>MWh sold</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((x) => (
                <tr key={x.label} className="border-t border-border tabular-nums whitespace-nowrap">
                  <td className="py-1 pr-3">{x.label}</td>
                  <td className="pr-3">{x.days}</td>
                  <td className="pr-3">{fmtEur(x.eur)}</td>
                  <td className="pr-3">{fmtEur(x.income)}</td>
                  <td className="pr-3">{fmtEur(x.refill)}</td>
                  <td className="pr-3">{fmtEur(x.costs)}</td>
                  <td>{x.sold.toFixed(2)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {data.length > 1 && (
          <div>
            <p className="text-xs text-muted-foreground mb-2">
              {live.length > 1 ? 'Live: running profit, euros per MW.' : 'Backtest: running profit, euros per MW. Not part of the live record. The gain has shrunk, and over the last 90 days it is not proven.'}
            </p>
            <div className="h-56" data-testid="energy-chart">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={data} margin={{ top: 5, right: 12, bottom: 0, left: 0 }}>
                  <CartesianGrid stroke={CHART.grid} strokeDasharray="3 3" />
                  <XAxis dataKey="day" tick={{ fill: CHART.axisText, fontSize: 11 }} minTickGap={40} />
                  <YAxis tick={{ fill: CHART.axisText, fontSize: 11 }} width={64} tickFormatter={(v: number) => fmtEur(v)} />
                  <ReferenceLine y={0} stroke={CHART.axisLine} />
                  <Tooltip {...TOOLTIP_STYLE} formatter={(v) => [fmtEur(Number(v)), 'Profit from calls']} />
                  <Line dataKey="total" stroke={SERIES.blue} strokeWidth={2} dot={false} isAnimationActive={false} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </div>
        )}
      </CardContent>
    </Card>
  )
}

function RecentDays({ r }: { r: ReserveRecordResponse }) {
  const days = [...new Set(r.recent.map((d) => d.day))]
  if (!days.length) return null
  const cell = (day: string, s: ReserveStrategy) => {
    const d = r.recent.find((x) => x.day === day && x.strategy === s)
    if (!d) return '-'
    return d.status === 'settled' ? fmtEur(d.eur) : d.status === 'pending' ? 'waiting' : 'no prices'
  }
  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-base">Logged reserve days</CardTitle>
        <CardDescription>
          Newest first, euros per MW. The first reserve day pays to half fill the battery, so it can be negative.
        </CardDescription>
      </CardHeader>
      <CardContent className="overflow-x-auto">
        <table className="w-full text-sm" data-testid="reserve-recent">
          <thead>
            <tr className="text-left text-xs text-muted-foreground">
              <th className="py-1 pr-3">Day</th>
              <th className="pr-3">Offered (UTC)</th>
              {r.strategies.map((s) => <th key={s} className="pr-3">{label(s)}</th>)}
            </tr>
          </thead>
          <tbody>
            {days.map((day) => (
              <tr key={day} className="border-t border-border tabular-nums whitespace-nowrap">
                <td className="py-1 pr-3">{day}</td>
                <td className="pr-3">
                  {r.recent.find((d) => d.day === day && d.strategy === 'stack')?.issued_at.slice(0, 16).replace('T', ' ') ?? '-'}
                </td>
                {r.strategies.map((s) => <td key={s} className="pr-3">{cell(day, s)}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
      </CardContent>
    </Card>
  )
}
