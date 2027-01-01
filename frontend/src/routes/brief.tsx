import { createFileRoute, Link } from '@tanstack/react-router'
import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { api, type BriefMove, type BriefResponse } from '@/lib/api'
import { hitCount, longDay, movePage, openCall, unusualText, writtenBy } from '@/lib/brief'
import { zoneName } from '@/lib/scales'
import { PanelError } from '@/components/PanelError'
import { StaleBanner } from '@/components/StaleBanner'

export const Route = createFileRoute('/brief')({
  component: BriefPage,
})

const SHOWN = 12

function BriefPage() {
  const { data, isLoading, error } = useQuery({
    queryKey: ['brief'],
    queryFn: api.brief,
    staleTime: 15 * 60 * 1000,
  })

  return (
    <div className="p-4 h-full overflow-y-auto">
      <StaleBanner datasetKey="brief" variant="inline" />
      <div className="max-w-4xl mx-auto space-y-6 pb-8">
        <header className="space-y-1">
          <h1 className="text-xl font-semibold">Daily brief</h1>
          {data?.as_of && (
            <p className="text-sm text-muted-foreground">
              {longDay(data.as_of)}
              {data.built_at && `, written at ${data.built_at.slice(11, 16)} UTC`}
            </p>
          )}
        </header>
        {isLoading && <div className="h-40 rounded-lg bg-card animate-pulse" aria-label="Loading" />}
        <PanelError error={error} title="Daily brief" />
        {data && !data.text && (
          <p className="text-sm text-muted-foreground" data-testid="brief-empty">
            {data.error
              ? `The last refresh could not build the brief (${data.error}).`
              : 'No brief yet: the next data refresh writes the first one.'}
          </p>
        )}
        {data?.text && <Brief data={data} text={data.text} />}
      </div>
    </div>
  )
}

function Brief({ data, text }: { data: BriefResponse; text: NonNullable<BriefResponse['text']> }) {
  return (
    <>
      <section className="space-y-3" data-testid="brief-text">
        <h2 className="text-2xl font-semibold tracking-tight text-balance">{text.headline}</h2>
        <p className="leading-relaxed max-w-[70ch]">{text.sentences.map((s) => s.text).join(' ')}</p>
        <p className="text-xs text-muted-foreground max-w-[80ch]">{writtenBy(text)}</p>
      </section>
      {data.missing.length > 0 && (
        <section className="text-sm" data-testid="brief-missing">
          <h2 className="font-semibold mb-1">Not in this brief</h2>
          <ul className="text-muted-foreground space-y-0.5">
            {data.missing.map((m) => (
              <li key={m}>{m}</li>
            ))}
          </ul>
        </section>
      )}
      <Moves moves={data.moves} />
      {data.calls && <Calls calls={data.calls} />}
    </>
  )
}

function Moves({ moves }: { moves: BriefMove[] }) {
  const [all, setAll] = useState(false)
  const rows = all ? moves : moves.slice(0, SHOWN)
  if (moves.length === 0) return null
  return (
    <section>
      <h2 className="text-sm font-semibold">Moves, the most unusual first</h2>
      <p className="text-xs text-muted-foreground mt-1 mb-2 max-w-[80ch]">
        A move is unusual when it is far from the usual change of the same series: a rise into a
        Saturday counts for more than a fall, because Saturdays are normally cheaper. Power prices and
        spreads are compared with the same weekday over a year, flows with every day, TTF and carbon
        with the last 250 trading days, storage with the same weeks of the five years before.
      </p>
      <ul className="divide-y divide-border border-y border-border" data-testid="brief-moves">
        {rows.map((m) => (
          <li key={m.id}>
            <Link
              to={movePage(m.to)}
              className="flex flex-col sm:flex-row sm:items-baseline gap-x-6 gap-y-0.5 py-2 hover:bg-secondary/50 transition-colors"
            >
              <span className="text-sm flex-1">{m.text}</span>
              <span className="text-xs text-muted-foreground tabular-nums sm:w-44 sm:text-right shrink-0">
                {unusualText(m)}
              </span>
            </Link>
          </li>
        ))}
      </ul>
      {moves.length > SHOWN && (
        <button
          type="button"
          onClick={() => setAll(!all)}
          aria-expanded={all}
          className="mt-2 text-sm text-primary hover:underline"
        >
          {all ? 'Show fewer' : `Show all ${moves.length} moves`}
        </button>
      )}
    </section>
  )
}

function Calls({ calls }: { calls: NonNullable<BriefResponse['calls']> }) {
  const { desk, readings, window_days } = calls
  return (
    <section className="space-y-3" data-testid="brief-calls">
      <h2 className="text-sm font-semibold">The site's own calls, last {window_days} days</h2>
      {desk.crps !== null && desk.crps_baseline !== null && (
        <p className="text-sm max-w-[70ch]">
          The forecast of German day-ahead prices missed by {desk.crps.toFixed(1)} EUR/MWh over{' '}
          {desk.n_days} delivery days, against {desk.crps_baseline.toFixed(1)} for repeating the day
          before (mean CRPS, lower is better).
        </p>
      )}
      {readings.length > 0 && (
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="text-xs text-muted-foreground border-b border-border">
                <th className="text-left font-normal py-1 pr-4">Fair-value reading</th>
                <th className="text-left font-normal py-1 pr-4">Open call</th>
                <th className="text-right font-normal py-1 pr-4">Right</th>
                <th className="text-right font-normal py-1">Simple rule right</th>
              </tr>
            </thead>
            <tbody>
              {readings.map((r) => (
                <tr key={r.zone} className="border-b border-border/50">
                  <td className="py-1.5 pr-4">{zoneName(r.zone)}</td>
                  <td className="py-1.5 pr-4 text-muted-foreground">{openCall(r)}</td>
                  <td className="py-1.5 pr-4 text-right tabular-nums">{hitCount(r.hit_rate, r.n_scored)}</td>
                  <td className="py-1.5 text-right tabular-nums">{hitCount(r.naive_hit_rate, r.n_scored)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <Link to="/track-record" className="inline-block text-sm text-primary hover:underline">
        Full track record
      </Link>
    </section>
  )
}
