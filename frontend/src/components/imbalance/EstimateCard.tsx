import { CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import type { ImbalanceEstimateResponse } from '@/lib/api'
import { clockLabel, dayLabel, deliveryTime, hourTicks } from '@/lib/deliveryTime'
import { ageText, estimateView, gapRows } from '@/lib/imbalanceEstimate'
import { fmt } from '@/lib/utils'

const TSO = 'https://www.netztransparenz.de/en/Balancing-Capacity/Imbalance-price/IP-estimator'
const eur = (v: number | null | undefined, d = 0) => fmt(v, d, ' €/MWh')

/** What a quarter-hour costs now, as the TSOs estimate it, and how far such estimates were from the settled price. */
export function EstimateCard({ data, now, loading, failed }: {
  data: ImbalanceEstimateResponse | undefined
  now: number
  loading: boolean
  failed: boolean
}) {
  const v = data ? estimateView(data.rows, now) : null
  const years = gapRows(data?.gap ?? [])
  return (
    <section className="bg-card border border-amber-500/40 rounded-lg p-4 space-y-3" data-testid="estimate">
      <div>
        <h2 className="text-sm font-medium text-foreground">Price now, estimated</h2>
        <p className="text-xs text-muted-foreground mt-0.5">
          The TSOs' <a href={TSO} target="_blank" rel="noreferrer" className="underline underline-offset-2">own estimate</a> from
          operational data, out about half an hour after each quarter-hour. Not the settled price, which comes weeks later.
        </p>
      </div>

      {loading && <p className="text-xs text-muted-foreground">Loading...</p>}
      {failed && !data && <p className="text-xs text-destructive" role="alert">The estimate could not be loaded.</p>}
      {data && !v && <p className="text-xs text-amber-400" role="status">No estimate is available right now.</p>}

      {v && (
        <>
          <div className="flex flex-wrap items-baseline gap-x-4 gap-y-1">
            <p className="text-2xl font-medium text-amber-400" data-testid="estimate-now">{eur(v.latest.eur)}</p>
            <p className="text-xs text-muted-foreground">
              estimate for {dayLabel(v.latest.day)}, {v.latest.slot} (German time), {ageText(v.latest.ageMin)} ago
            </p>
          </div>
          {v.latest.late && (
            <p className="text-xs text-amber-400" role="status">No newer estimate has arrived: this is not the current price.</p>
          )}
          {v.latest.incomplete && (
            <p className="text-xs text-amber-400">Part of the TSOs' data was missing for this quarter-hour: less reliable.</p>
          )}
          <p className="text-xs text-muted-foreground">
            {dayLabel(v.latest.day)} so far: average <span className="text-foreground">{eur(v.day.mean)}</span>, lowest{' '}
            <span className="text-foreground">{eur(v.day.min)}</span>, highest <span className="text-foreground">{eur(v.day.max)}</span>
          </p>
          <ResponsiveContainer width="100%" height={180}>
            <LineChart data={v.points} margin={{ top: 4, right: 8, bottom: 4, left: 0 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
              <XAxis
                dataKey="t" type="number" domain={['dataMin', 'dataMax']} ticks={hourTicks(v.points, 6)}
                tick={{ fontSize: 9, fill: '#64748b' }} tickLine={false}
                tickFormatter={(t: number) => (deliveryTime(t).hour === 0 ? dayLabel(deliveryTime(t).day) : clockLabel(t))}
              />
              <YAxis tick={{ fontSize: 9, fill: '#64748b' }} tickLine={false} width={42} />
              <ReferenceLine y={0} stroke="#475569" />
              <Tooltip
                contentStyle={{ background: '#0f1117', border: '1px solid #1e293b', fontSize: 10 }}
                labelFormatter={(t) => `${dayLabel(deliveryTime(Number(t)).day)} ${clockLabel(Number(t))}`}
                formatter={(x) => [typeof x === 'number' ? eur(x, 1) : '--', 'Estimate']}
              />
              <Line type="stepAfter" dataKey="est" stroke="#f59e0b" strokeWidth={1.5} strokeDasharray="4 2" dot={false} isAnimationActive={false} />
            </LineChart>
          </ResponsiveContainer>
        </>
      )}

      {data?.build_error && (
        <p className="text-xs text-destructive" role="alert">The last refresh could not compare it with the settled price ({data.build_error}).</p>
      )}
      {years.length > 0 && (
        <div>
          <p className="text-xs text-muted-foreground mb-1">How far the estimate was from the settled price, in €/MWh</p>
          <div className="overflow-x-auto">
            <table className="w-full text-xs" data-testid="estimate-gap">
              <thead>
                <tr className="text-muted-foreground">
                  <th rowSpan={2} className="text-left font-normal py-1 pr-1 align-bottom border-b border-border">Year</th>
                  <th colSpan={3} className="text-center font-normal px-1 sm:px-2">All quarter-hours</th>
                  <th colSpan={3} className="text-center font-normal px-1 sm:px-2 border-l border-border">Dearest 1%</th>
                </tr>
                <tr className="text-muted-foreground border-b border-border">
                  <th className="text-right font-normal px-1 sm:px-2">Half within</th>
                  <th className="text-right font-normal px-1 sm:px-2">Average</th>
                  <th className="text-right font-normal px-1 sm:px-2">Worst</th>
                  <th className="text-right font-normal px-1 sm:px-2 border-l border-border">Half within</th>
                  <th className="text-right font-normal px-1 sm:px-2">Average</th>
                  <th className="text-right font-normal px-1 sm:px-2">Price</th>
                </tr>
              </thead>
              <tbody className="font-mono">
                {years.map(({ all, dear }) => (
                  <tr key={all.year} className="border-b border-border/50">
                    <td className="py-1 pr-1">{all.year}</td>
                    <td className="px-1 sm:px-2 text-right">{fmt(all.median_gap, 1)}</td>
                    <td className="px-1 sm:px-2 text-right">{fmt(all.mean_gap, 1)}</td>
                    <td className="px-1 sm:px-2 text-right">{fmt(all.max_gap, 0)}</td>
                    <td className="px-1 sm:px-2 text-right border-l border-border">{fmt(dear?.median_gap, 1)}</td>
                    <td className="px-1 sm:px-2 text-right">{fmt(dear?.mean_gap, 1)}</td>
                    <td className="px-1 sm:px-2 text-right">{fmt(dear?.mean_settled, 0)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="text-xs text-muted-foreground mt-2">
            Usually close, but a single estimate can be wrong by thousands of euros with nothing to flag it at the time.
          </p>
        </div>
      )}
    </section>
  )
}
