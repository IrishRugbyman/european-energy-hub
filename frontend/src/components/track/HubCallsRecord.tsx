import { useQuery } from '@tanstack/react-query'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { api, type HubCallsResponse } from '@/lib/api'
import { backtestAtLiveLag, callText, hitText, outcomeText, referenceText, zoneList } from '@/lib/hubCalls'
import { cn, fmt } from '@/lib/utils'

const utc = (iso: string) => `${iso.slice(0, 16).replace('T', ' ')} UTC`
const pct = (x: number | null) => (x === null ? '-' : `${Math.round(x * 100)}%`)
const eur = (x: number | null) => (x === null ? '-' : `${x > 0 ? '+' : ''}${fmt(x, 1)}`)

export function HubCallsRecord() {
  const q = useQuery({ queryKey: ['track-record', 'hub-calls'], queryFn: api.trackRecordHubCalls, staleTime: 15 * 60 * 1000 })
  if (q.isLoading) return <p className="text-sm text-muted-foreground">Loading the hub's calls...</p>
  if (q.error || !q.data) return <p className="text-sm text-destructive">Could not load the hub's calls: {String(q.error)}</p>
  const r = q.data
  const all = r.summary.find((s) => s.zone === 'ALL' && s.strength === 'all')
  return (
    <div className="space-y-4">
      <div className="space-y-1">
        <h2 className="text-lg font-semibold">Day-ahead price, fair-value reading</h2>
        <p className="text-sm text-muted-foreground max-w-3xl">
          The <span className="font-medium">/spreads</span> page reads each zone as RICH (the day-ahead price is above its
          fair-value model) or CHEAP (below it). Read as a call, RICH says the price comes back down and CHEAP that it comes
          back up. Each refresh logs that call to the forecast ledger for the first delivery day whose auction result is not
          yet public, weekdays only, and it is scored once that result is. FAIR readings are logged too and make no call.
        </p>
        <p className="text-sm max-w-3xl">
          Prices come back to their recent average anyway, so each call is set against a rule with no model in it: a price above
          its own 30-weekday mean falls, below it rises. {referenceText(r.summary, r.backtest)}
        </p>
        <p className="text-xs text-muted-foreground" data-testid="hub-calls-status">
          {r.first_issue
            ? `Live since ${r.first_issue.slice(0, 10)}: ${all?.n_calls ?? 0} calls, ${all?.n_scored ?? 0} scored`
            : 'Live record: no call issued yet. The first is logged at the next refresh.'}
          {r.built_at && ` · table built ${utc(r.built_at)}`}
        </p>
      </div>
      {r.build_error && (
        <p className="text-sm text-destructive border border-destructive/40 rounded-md p-3" role="alert">
          The last refresh could not build this record ({r.build_error}). An empty table below does not mean that no call was issued.
        </p>
      )}
      <Summary r={r} />
      <Recent r={r} />
      <p className="text-xs text-muted-foreground max-w-3xl">
        Not a trade: the day-ahead index cannot be held from one delivery day to the next, so there is no P&amp;L; the gain is
        the move in the called direction in €/MWh. "By chance" is how often the price moved the called way over the same
        days. The backtest refits the model on every past day, on the data up to that day, and applies the live rule; its
        calls overlap, so they are worth fewer independent ones. Five calls logged on 2026-12-19 for a Sunday, before the
        weekday rule, stay listed and are not counted. The live record starts with the first call logged.
      </p>
    </div>
  )
}

function Summary({ r }: { r: HubCallsResponse }) {
  const zones = r.summary.length ? ['ALL', ...zoneList(r.summary)] : [...new Set(r.backtest.map((b) => b.zone))]
  if (zones.length === 0) {
    return (
      <Card>
        <CardHeader>
          <CardTitle className="text-base">Hit rate</CardTitle>
          <CardDescription>Nothing scored yet.</CardDescription>
        </CardHeader>
      </Card>
    )
  }
  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-base">Hit rate by zone</CardTitle>
        <CardDescription>
          Live calls beside the backtest of the same rule at the same lag. A count replaces the rate until {r.min_scored} calls are scored.
          {r.backtest_run_id && ` Backtest run ${r.backtest_run_id}.`}
        </CardDescription>
      </CardHeader>
      <CardContent className="overflow-x-auto">
        <table className="w-full text-sm" data-testid="hub-calls-summary">
          <thead>
            <tr className="text-left text-xs text-muted-foreground">
              <th className="py-1 pr-3">Zone</th>
              <th className="pr-3">Calls</th>
              <th className="pr-3">Scored</th>
              <th className="pr-3">Live hit rate</th>
              <th className="pr-3">No-model rule</th>
              <th className="pr-3">By chance</th>
              <th className="pr-3">Median gain</th>
              <th className="pr-3">Lag</th>
              <th className="pr-3">Backtest hit rate</th>
              <th className="pr-3">Backtest no-model rule</th>
              <th>Backtest calls</th>
            </tr>
          </thead>
          <tbody>
            {zones.map((z) => {
              const s = r.summary.find((x) => x.zone === z && x.strength === 'all')
              const b = backtestAtLiveLag(z, r.summary, r.backtest)
              return (
                <tr key={z} className={cn('border-t border-border', z === 'ALL' && 'font-medium')}>
                  <td className="py-1 pr-3 whitespace-nowrap">{z === 'ALL' ? 'All zones' : z}</td>
                  <td className="pr-3 tabular-nums">{s?.n_calls ?? 0}</td>
                  <td className="pr-3 tabular-nums">{s?.n_scored ?? 0}</td>
                  <td className="pr-3 tabular-nums">{s ? hitText(s, r.min_scored) : '-'}</td>
                  <td className="pr-3 tabular-nums">{pct(s?.naive_hit ?? null)}</td>
                  <td className="pr-3 tabular-nums">{pct(s?.expected_hit ?? null)}</td>
                  <td className="pr-3 tabular-nums">{eur(s?.median_edge ?? null)}</td>
                  <td className="pr-3 tabular-nums">{s?.mean_lag == null ? '-' : `${fmt(s.mean_lag, 1)} d`}</td>
                  <td className="pr-3 tabular-nums">{b ? pct(b.hit_rate) : '-'}</td>
                  <td className="pr-3 tabular-nums">{b ? pct(b.naive_hit) : '-'}</td>
                  <td className="tabular-nums">{b ? b.n_calls : '-'}</td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </CardContent>
    </Card>
  )
}

function Recent({ r }: { r: HubCallsResponse }) {
  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-base">Recent calls</CardTitle>
        <CardDescription>Newest target day first, every zone, FAIR readings included.</CardDescription>
      </CardHeader>
      <CardContent className="overflow-x-auto">
        {r.recent.length === 0 ? (
          <p className="text-sm text-muted-foreground">No call logged yet.</p>
        ) : (
          <table className="w-full text-sm" data-testid="hub-calls-recent">
            <thead>
              <tr className="text-left text-xs text-muted-foreground">
                <th className="py-1 pr-3">Target day</th>
                <th className="pr-3">Zone</th>
                <th className="pr-3">Reading of</th>
                <th className="pr-3">Reading</th>
                <th className="pr-3">Call</th>
                <th className="pr-3">Price then</th>
                <th className="pr-3">Price on target</th>
                <th>Result</th>
              </tr>
            </thead>
            <tbody>
              {r.recent.map((c) => (
                <tr key={`${c.zone}-${c.target_date}`} className="border-t border-border">
                  <td className="py-1 pr-3 tabular-nums whitespace-nowrap">{c.target_date}</td>
                  <td className="pr-3 whitespace-nowrap">{c.zone}</td>
                  <td className="pr-3 tabular-nums">{c.ref_date}</td>
                  <td className="pr-3">
                    {c.reading} <span className="text-muted-foreground">z {fmt(c.zscore, 2)}</span>
                  </td>
                  <td className="pr-3">{callText(c.direction)}</td>
                  <td className="pr-3 tabular-nums">{fmt(c.ref_price, 1)}</td>
                  <td className="pr-3 tabular-nums">{c.target_price === null ? '-' : fmt(c.target_price, 1)}</td>
                  <td className={cn(c.counted && c.hit === true && 'text-emerald-400', c.counted && c.hit === false && 'text-rose-400')}>
                    {outcomeText(c)}
                    {c.change !== null && c.direction !== 'none' && (
                      <span className="text-muted-foreground tabular-nums"> ({eur(c.change)})</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </CardContent>
    </Card>
  )
}
