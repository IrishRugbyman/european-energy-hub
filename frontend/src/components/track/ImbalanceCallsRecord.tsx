import { useQuery } from '@tanstack/react-query'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { api } from '@/lib/api'
import { hitText, imbalanceOutcomeText, imbalanceReferenceText } from '@/lib/hubCalls'
import { cn, fmt } from '@/lib/utils'

const pct = (x: number | null) => (x === null ? '-' : `${Math.round(x * 100)}%`)
const brier = (x: number | null) => (x === null ? '-' : fmt(x, 3))

/** The /imbalance next-day direction, as logged each evening, beside what the weekday alone says. */
export function ImbalanceCallsRecord() {
  const q = useQuery({
    queryKey: ['track-record', 'imbalance-calls'],
    queryFn: api.trackRecordImbalanceCalls,
    staleTime: 15 * 60 * 1000,
  })
  if (q.isLoading) return <p className="text-sm text-muted-foreground">Loading the imbalance calls...</p>
  if (q.error || !q.data) return <p className="text-sm text-destructive">Could not load the imbalance calls: {String(q.error)}</p>
  const r = q.data
  const s = r.summary
  return (
    <section className="space-y-4" aria-labelledby="imbalance-calls-title">
      <div className="space-y-1">
        <h2 id="imbalance-calls-title" className="text-lg font-semibold">German imbalance price, next day</h2>
        <p className="text-sm text-muted-foreground max-w-3xl">
          Each evening the hub calls whether tomorrow's average imbalance price (reBAP) will be above or below the average of the
          five days before it. It uses the model of the <span className="font-medium">/imbalance</span> page, with only what is
          published that evening: the reBAP itself comes out two to three weeks late, so each call is scored about three weeks after its day.
        </p>
        <p className="text-sm max-w-3xl">
          The imbalance price follows a weekly pattern, so each call is set against the weekday alone. {imbalanceReferenceText(r.backtest)}
        </p>
        <p className="text-xs text-muted-foreground" data-testid="imbalance-calls-status">
          {s ? `${s.n_calls} calls, ${s.n_scored} scored, ${s.n_pending} waiting` : 'No call logged yet. The first comes with an evening refresh.'}
        </p>
      </div>
      {r.build_error && (
        <p className="text-sm text-destructive border border-destructive/40 rounded-md p-3" role="alert">
          The last refresh could not build this record ({r.build_error}). An empty table below does not mean that no call was issued.
        </p>
      )}
      <Card>
        <CardHeader>
          <CardTitle className="text-base">Hit rate, live and backtest</CardTitle>
          <CardDescription>
            Brier scores the probability: lower is better, 0.25 is a coin. A count replaces the live rate until {r.min_scored} calls are scored.
            {r.backtest_run_id && ` Backtest run ${r.backtest_run_id}.`}
          </CardDescription>
        </CardHeader>
        <CardContent className="overflow-x-auto">
          <table className="w-full text-sm" data-testid="imbalance-calls-summary">
            <thead>
              <tr className="text-left text-xs text-muted-foreground">
                <th className="py-1 pr-3">Period</th>
                <th className="pr-3">Days</th>
                <th className="pr-3">Model</th>
                <th className="pr-3">Weekday alone</th>
                <th className="pr-3">Brier, model</th>
                <th>Brier, weekday</th>
              </tr>
            </thead>
            <tbody>
              <tr className="border-t border-border font-medium">
                <td className="py-1 pr-3 whitespace-nowrap">Live</td>
                <td className="pr-3 tabular-nums">{s?.n_scored ?? 0}</td>
                <td className="pr-3 tabular-nums">{s ? hitText(s, r.min_scored) : '-'}</td>
                <td className="pr-3 tabular-nums">{pct(s?.weekday_hit ?? null)}</td>
                <td className="pr-3 tabular-nums">{brier(s?.brier ?? null)}</td>
                <td className="tabular-nums">{brier(s?.brier_weekday ?? null)}</td>
              </tr>
              {r.backtest.map((b) => (
                <tr key={b.period} className="border-t border-border">
                  <td className="py-1 pr-3 whitespace-nowrap">{b.period === 'all' ? 'Backtest, all' : `Backtest ${b.period}`}</td>
                  <td className="pr-3 tabular-nums">{b.n_calls}</td>
                  <td className="pr-3 tabular-nums">{pct(b.hit_rate)}</td>
                  <td className="pr-3 tabular-nums">{pct(b.weekday_hit)}</td>
                  <td className="pr-3 tabular-nums">{brier(b.brier)}</td>
                  <td className="tabular-nums">{brier(b.brier_weekday)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </CardContent>
      </Card>
      {r.recent.length > 0 && (
        <Card>
          <CardHeader>
            <CardTitle className="text-base">Recent imbalance calls</CardTitle>
            <CardDescription>Newest day first. The chance is that of a price above the five-day average.</CardDescription>
          </CardHeader>
          <CardContent className="overflow-x-auto">
            <table className="w-full text-sm" data-testid="imbalance-calls-recent">
              <thead>
                <tr className="text-left text-xs text-muted-foreground">
                  <th className="py-1 pr-3">Day</th>
                  <th className="pr-3">Call</th>
                  <th className="pr-3">Chance above</th>
                  <th className="pr-3">Weekday alone</th>
                  <th className="pr-3">Landed (€/MWh)</th>
                  <th>Result</th>
                </tr>
              </thead>
              <tbody>
                {r.recent.map((c) => (
                  <tr key={c.target_date} className="border-t border-border">
                    <td className="py-1 pr-3 tabular-nums whitespace-nowrap">{c.target_date}</td>
                    <td className="pr-3">{c.direction}</td>
                    <td className="pr-3 tabular-nums">{pct(c.p_above)}</td>
                    <td className="pr-3 tabular-nums">{pct(c.p_weekday)}</td>
                    <td className="pr-3 tabular-nums">{c.excess === null ? '-' : `${c.excess > 0 ? '+' : ''}${fmt(c.excess, 1)}`}</td>
                    <td className={cn('whitespace-nowrap', c.hit === true && 'text-emerald-400', c.hit === false && 'text-rose-400')}>
                      {imbalanceOutcomeText(c)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </CardContent>
        </Card>
      )}
    </section>
  )
}
