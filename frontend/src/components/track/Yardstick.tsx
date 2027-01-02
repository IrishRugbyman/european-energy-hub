import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { api } from '@/lib/api'
import { modelLabel } from '@/lib/trackRecord'
import { standing, verdict } from '@/lib/yardstick'
import { fmt } from '@/lib/utils'

const TOP = 8
const LINK = 'underline underline-offset-2'

/** The desk's live forecasts against public models that forecast the same prices before the same auction. */
export function Yardstick() {
  const q = useQuery({ queryKey: ['track-record', 'yardstick'], queryFn: api.trackRecordYardstick, staleTime: 15 * 60 * 1000 })
  const [picked, setPicked] = useState<string | null>(null)
  const [all, setAll] = useState(false)
  const d = q.data
  const model = picked ?? d?.desk_models[0]
  const rows = d?.rows.filter((r) => r.desk_model === model) ?? []
  return (
    <Card>
      <CardHeader>
        <CardTitle>Against outside models</CardTitle>
        <CardDescription className="max-w-4xl">
          <a href="https://energybench.live" target="_blank" rel="noreferrer" className={LINK}>EnergyBench</a> has some 40 public
          forecasting models predict the same German prices every day at 11:30, before the auction. Both sides are live forecasts, scored
          on the same days and the same auction price: the average error in €/MWh, lower is better.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-3">
        {q.isLoading && <p className="text-sm text-muted-foreground">Loading the comparison...</p>}
        {q.error && <p className="text-sm text-destructive">Could not load the comparison: {String(q.error)}</p>}
        {d?.build_error && (
          <p className="text-sm text-destructive" role="alert">The last refresh could not build this comparison ({d.build_error}).</p>
        )}
        {d && !d.build_error && !rows.length && (
          <p className="text-sm text-muted-foreground" data-testid="yardstick-empty">No day is scored on both sides yet.</p>
        )}
        {d && rows.length > 0 && (
          <>
            <label className="flex flex-wrap items-center gap-2 text-sm">
              <span className="text-muted-foreground">Desk model</span>
              <select
                className="max-w-full rounded-md border border-border bg-background px-2 py-1 text-sm"
                value={model}
                onChange={(e) => setPicked(e.target.value)}
              >
                {d.desk_models.map((m) => <option key={m} value={m}>{modelLabel(m)}</option>)}
              </select>
            </label>
            <p className="text-sm max-w-4xl" data-testid="yardstick-standing">{standing(rows)}</p>
            <div className="overflow-x-auto">
              <table className="w-full text-sm" data-testid="yardstick-table">
                <thead>
                  <tr className="text-xs text-muted-foreground border-b border-border">
                    <th className="text-left font-normal py-1 pr-3">EnergyBench model</th>
                    <th className="text-right font-normal px-2">Days</th>
                    <th className="text-right font-normal px-2">Its error</th>
                    <th className="text-right font-normal px-2">Desk's error</th>
                    <th className="text-right font-normal px-2">Days desk closer</th>
                    <th className="text-left font-normal px-2">Reading</th>
                  </tr>
                </thead>
                <tbody className="font-mono">
                  {(all ? rows : rows.slice(0, TOP)).map((r) => (
                    <tr key={r.model} className="border-b border-border/50">
                      <td className="py-1.5 pr-3">{r.model}</td>
                      <td className="px-2 text-right">{r.n_days}</td>
                      <td className="px-2 text-right">{fmt(r.mae, 1)}</td>
                      <td className="px-2 text-right">{fmt(r.desk_mae, 1)}</td>
                      <td className="px-2 text-right whitespace-nowrap">{r.days_closer} of {r.n_days}</td>
                      <td className="px-2 font-sans text-xs whitespace-nowrap">{verdict(r, d.min_paired_days)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {rows.length > TOP && (
              <Button variant="outline" size="sm" onClick={() => setAll(!all)}>
                {all ? `Show the ${TOP} strongest` : `Show all ${rows.length}`}
              </Button>
            )}
          </>
        )}
        <p className="text-xs text-muted-foreground max-w-4xl">
          Strongest first. Names ending in _cov were also given weather and load forecasts. The headline is issued at 10:50, 40 minutes
          before theirs; some challengers run a little later. A difference counts as proven only after {d?.min_paired_days ?? 20} shared days
          and a test that allows for comparing with many models at once. EnergyBench's own site shows other figures: it scores
          quarter-hours, here averaged to hours, and on some days its German price is not the day-ahead auction price.
          Forecast data: Foretec Energy Bench (E. Genov, 2026),{' '}
          <a href="https://doi.org/10.57967/hf/11052" target="_blank" rel="noreferrer" className={LINK}>doi 10.57967/hf/11052</a>,{' '}
          <a href="https://creativecommons.org/licenses/by/4.0/" target="_blank" rel="noreferrer" className={LINK}>CC BY 4.0</a>.
        </p>
      </CardContent>
    </Card>
  )
}
