import { useQuery } from '@tanstack/react-query'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { api, type HeatCallBacktestRow } from '@/lib/api'
import { heatOutcomeText, heatReferenceText, heatScoreReady, plantName, shareText } from '@/lib/hubCalls'
import { cn, fmt } from '@/lib/utils'

const num = (x: number | null) => (x === null ? '-' : fmt(x, 2))

function rowLabel(b: HeatCallBacktestRow): string {
  if (b.scope === 'all') return 'Backtest, all'
  return b.scope === 'year' ? `Backtest ${b.key}` : plantName(b.key)
}

/** The /generation heat alert for French nuclear plants, beside "cut two days earlier". */
export function HeatCallsRecord() {
  const q = useQuery({
    queryKey: ['track-record', 'heat-calls'],
    queryFn: api.trackRecordHeatCalls,
    staleTime: 15 * 60 * 1000,
  })
  if (q.isLoading) return <p className="text-sm text-muted-foreground">Loading the heat alerts...</p>
  if (q.error || !q.data) return <p className="text-sm text-destructive">Could not load the heat alerts: {String(q.error)}</p>
  const r = q.data
  const s = r.summary
  const asRate = s !== null && heatScoreReady(s, r.min_events)
  const overall = r.backtest.filter((b) => b.scope !== 'plant')
  const plants = r.backtest.filter((b) => b.scope === 'plant')
  return (
    <section className="space-y-4" aria-labelledby="heat-calls-title">
      <div className="space-y-1">
        <h2 id="heat-calls-title" className="text-lg font-semibold">French nuclear heat alert, next day</h2>
        <p className="text-sm text-muted-foreground max-w-3xl">
          From May to September the hub logs, for each of the nine plants on the <span className="font-medium">/generation</span> page,
          whether tomorrow's forecast puts its cooling water at 24°C or more (watch, warning or critical). The alert is right if EDF reports
          that day a unit held below capacity for environmental reasons.
        </p>
        <p className="text-sm max-w-3xl">
          Cuts come in runs, so the alert is set against a rule without weather: the plant was cut two days earlier. {heatReferenceText(r.backtest)}
        </p>
        <p className="text-xs text-muted-foreground" data-testid="heat-calls-status">
          {s
            ? `${s.n_calls} plant-days logged, ${s.n_scored} scored, ${s.n_pending} waiting${s.n_expired ? `, ${s.n_expired} never observed` : ''}`
            : 'No call logged yet. The first will be for 1 May: the alert is off from October to April.'}
        </p>
      </div>
      {r.build_error && (
        <p className="text-sm text-destructive border border-destructive/40 rounded-md p-3" role="alert">
          The last refresh could not build this record ({r.build_error}). An empty table below does not mean that no call was issued.
        </p>
      )}
      <Card>
        <CardHeader>
          <CardTitle className="text-base">Alerts and cuts, live and backtest</CardTitle>
          <CardDescription>
            Counted in plant-days. The score is hits / (hits + false alarms + misses): 1 is perfect, 0 is never right.
            Live shares appear once {r.min_events} plant-days had an alert or a cut.
            {r.backtest_run_id && ` Backtest run ${r.backtest_run_id}.`}
          </CardDescription>
        </CardHeader>
        <CardContent className="overflow-x-auto">
          <table className="w-full text-sm" data-testid="heat-calls-summary">
            <thead>
              <tr className="text-left text-xs text-muted-foreground">
                <th className="py-1 pr-3">Period</th>
                <th className="pr-3">Alerts followed by a cut</th>
                <th className="pr-3">Cuts with an alert</th>
                <th className="pr-3">Score, alert</th>
                <th>Score, no weather</th>
              </tr>
            </thead>
            <tbody>
              <tr className="border-t border-border font-medium">
                <td className="py-1 pr-3 whitespace-nowrap">Live</td>
                <td className="pr-3 tabular-nums whitespace-nowrap">{s ? shareText(s.n_hit, s.n_alert, asRate) : '-'}</td>
                <td className="pr-3 tabular-nums whitespace-nowrap">{s ? shareText(s.n_hit, s.n_cut, asRate) : '-'}</td>
                <td className="pr-3 tabular-nums">{asRate ? num(s.csi) : '-'}</td>
                <td className="tabular-nums">{asRate ? num(s.ref_csi) : '-'}</td>
              </tr>
              {overall.map((b) => <BacktestRow key={b.key} b={b} />)}
              {plants.length > 0 && (
                <tr className="border-t border-border text-xs text-muted-foreground">
                  <td className="pt-3 pb-1" colSpan={5}>Backtest by plant, all summers</td>
                </tr>
              )}
              {plants.map((b) => <BacktestRow key={b.key} b={b} />)}
            </tbody>
          </table>
        </CardContent>
      </Card>
      {r.recent.length > 0 && (
        <Card>
          <CardHeader>
            <CardTitle className="text-base">Recent alerts and cuts</CardTitle>
            <CardDescription>Newest day first. Days with neither an alert nor a cut are counted above, not listed.</CardDescription>
          </CardHeader>
          <CardContent className="overflow-x-auto">
            <table className="w-full text-sm" data-testid="heat-calls-recent">
              <thead>
                <tr className="text-left text-xs text-muted-foreground">
                  <th className="py-1 pr-3">Day</th>
                  <th className="pr-3">Plant</th>
                  <th className="pr-3">Level</th>
                  <th className="pr-3">Result</th>
                  <th className="pr-3">Air max (°C)</th>
                  <th>River est. (°C)</th>
                </tr>
              </thead>
              <tbody>
                {r.recent.map((c) => {
                  const right = c.cut !== null && c.cut === c.alert
                  return (
                    <tr key={`${c.target_date}-${c.plant_code}`} className="border-t border-border">
                      <td className="py-1 pr-3 tabular-nums whitespace-nowrap">{c.target_date}</td>
                      <td className="pr-3 whitespace-nowrap">{plantName(c.plant_code)}</td>
                      <td className="pr-3">{c.level}</td>
                      <td className={cn('pr-3 whitespace-nowrap', c.cut !== null && (right ? 'text-emerald-400' : 'text-rose-400'))}>
                        {heatOutcomeText(c)}
                      </td>
                      <td className="pr-3 tabular-nums">{fmt(c.temp_max_c, 1)}</td>
                      <td className="tabular-nums">{fmt(c.river_c, 1)}</td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </CardContent>
        </Card>
      )}
    </section>
  )
}

function BacktestRow({ b }: { b: HeatCallBacktestRow }) {
  return (
    <tr className="border-t border-border">
      <td className="py-1 pr-3 whitespace-nowrap">{rowLabel(b)}</td>
      <td className="pr-3 tabular-nums whitespace-nowrap">{shareText(b.n_hit, b.n_alert)}</td>
      <td className="pr-3 tabular-nums whitespace-nowrap">{shareText(b.n_hit, b.n_cut)}</td>
      <td className="pr-3 tabular-nums">{num(b.csi)}</td>
      <td className="tabular-nums">{num(b.ref_csi)}</td>
    </tr>
  )
}
