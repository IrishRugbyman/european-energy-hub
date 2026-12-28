import { useMemo, useState } from 'react'
import { X } from 'lucide-react'
import type { GenMapItem, PowerLatestRow } from '@/lib/api'
import { priceDeltaColor, zoneName } from '@/lib/scales'

type ZoneSortKey = 'base_eur' | 'vs_30d_pct' | 'pct_rank_2yr' | 'neg_hours' | 'renewable_pct' | 'day_range_eur'

export function ZoneTable({
  power,
  gen,
  prices,
  when,
  onSelect,
  onClose,
}: {
  power: PowerLatestRow[]
  /** Price of each zone at the moment on the map. */
  prices: Record<string, number | null>
  /** That moment in words. */
  when: string
  gen: GenMapItem[]
  onSelect: (zone: string) => void
  onClose: () => void
}) {
  const [sortKey, setSortKey] = useState<ZoneSortKey>('base_eur')
  const [sortAsc, setSortAsc] = useState(false)

  const reByZone = useMemo(() => {
    const m: Record<string, number | null> = {}
    gen.forEach((g) => { m[g.zone] = g.renewable_pct })
    return m
  }, [gen])

  const rows = useMemo(() => {
    return [...power]
      .map((r) => ({ ...r, base_eur: prices[r.zone] ?? null, renewable_pct: reByZone[r.zone] ?? null }))
      .sort((a, b) => {
        const av = (a as Record<string, number | null | string>)[sortKey] as number | null
        const bv = (b as Record<string, number | null | string>)[sortKey] as number | null
        const diff = (av ?? (sortAsc ? Infinity : -Infinity)) - (bv ?? (sortAsc ? Infinity : -Infinity))
        return sortAsc ? diff : -diff
      })
  }, [power, prices, reByZone, sortKey, sortAsc])

  const toggleSort = (key: ZoneSortKey) => {
    if (sortKey === key) setSortAsc((v) => !v)
    else { setSortKey(key); setSortAsc(false) }
  }

  const sortArrow = (key: ZoneSortKey) => sortKey === key ? (sortAsc ? ' ▲' : ' ▼') : ''

  const fmtPrice = (v: number | null) => v != null ? `${v.toFixed(0)}` : '--'
  const fmtDelta = (v: number | null) => {
    if (v == null) return '--'
    return `${v >= 0 ? '+' : ''}${v.toFixed(1)}%`
  }
  const fmtRank = (v: number | null) => v != null ? `${v.toFixed(0)}th` : '--'
  const fmtPct = (v: number | null) => v != null ? `${v.toFixed(0)}%` : '--'

  const headerBtn = (key: ZoneSortKey, label: string) => (
    <th
      className="px-2 py-1.5 text-right font-normal text-muted-foreground cursor-pointer select-none hover:text-foreground whitespace-nowrap"
      onClick={() => toggleSort(key)}
    >
      {label}{sortArrow(key)}
    </th>
  )

  return (
    <div className="flex flex-col h-full">
      <div className="flex items-center justify-between px-4 py-3 border-b border-border">
        <span className="font-medium text-sm">All zones, {when}</span>
        <button onClick={onClose} aria-label="Close" className="text-muted-foreground hover:text-foreground">
          <X className="w-4 h-4" />
        </button>
      </div>

      <div className="flex-1 overflow-y-auto">
        <table className="w-full text-xs">
          <thead className="sticky top-0 bg-card border-b border-border">
            <tr>
              <th className="text-left px-4 py-1.5 font-normal text-muted-foreground">Zone</th>
              {headerBtn('base_eur', '€/MWh')}
              {headerBtn('day_range_eur', 'Range')}
              {headerBtn('vs_30d_pct', 'vs 30d')}
              {headerBtn('pct_rank_2yr', '2yr %')}
              {headerBtn('neg_hours', 'Neg')}
              {headerBtn('renewable_pct', 'RE%')}
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => {
              const vsColor = priceDeltaColor(r.vs_30d_pct)
              const reColor = r.renewable_pct == null ? '#64748b' : r.renewable_pct >= 60 ? '#4ade80' : r.renewable_pct >= 30 ? '#fbbf24' : '#f87171'
              return (
                <tr
                  key={r.zone}
                  className="border-b border-border/40 hover:bg-secondary/50 cursor-pointer"
                  onClick={() => onSelect(r.zone)}
                >
                  <td className="px-4 py-1.5 font-mono text-foreground whitespace-nowrap" title={zoneName(r.zone)}>{r.zone}</td>
                  <td className="px-2 py-1.5 text-right font-medium text-foreground">{fmtPrice(r.base_eur)}</td>
                  <td className="px-2 py-1.5 text-right text-muted-foreground">{fmtPrice(r.day_range_eur)}</td>
                  <td className="px-2 py-1.5 text-right" style={{ color: vsColor }}>{fmtDelta(r.vs_30d_pct)}</td>
                  <td className="px-2 py-1.5 text-right text-muted-foreground">{fmtRank(r.pct_rank_2yr)}</td>
                  <td className="px-2 py-1.5 text-right text-muted-foreground">{r.neg_hours ?? 0}h</td>
                  <td className="px-2 py-1.5 text-right" style={{ color: reColor }}>{fmtPct(r.renewable_pct)}</td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>

      <div className="px-4 py-2 border-t border-border text-xs text-muted-foreground">
        Click a row to open zone detail - click column headers to sort
      </div>
    </div>
  )
}
