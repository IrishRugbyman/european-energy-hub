import { useMemo, useState } from 'react'
import { X } from 'lucide-react'
import type { CongestionRow, DivergenceLatestRow } from '@/lib/api'

type BorderSortKey = 'diff' | 'util' | 'ntc'

export function BordersTable({
  divergence,
  congestion,
  when,
  onSelect,
  onClose,
}: {
  when: string
  divergence: DivergenceLatestRow[]
  congestion: CongestionRow[]
  onSelect: (fz: string, tz: string) => void
  onClose: () => void
}) {
  const [sortKey, setSortKey] = useState<BorderSortKey>('diff')
  const [sortAsc, setSortAsc] = useState(false)

  const congMap = useMemo(() => {
    const m: Record<string, CongestionRow> = {}
    congestion.forEach((r) => { m[`${r.from_zone}|${r.to_zone}`] = r })
    return m
  }, [congestion])

  const rows = useMemo(() => {
    return [...divergence]
      .map((d) => {
        const cong = congMap[`${d.from_zone}|${d.to_zone}`] ?? congMap[`${d.to_zone}|${d.from_zone}`]
        return {
          from_zone: d.from_zone,
          to_zone: d.to_zone,
          diff: d.diff_eur_mwh ?? null,       // signed: positive = from is more expensive
          diffAbs: d.diff_eur_mwh != null ? Math.abs(d.diff_eur_mwh) : null,
          util: cong?.utilization_pct ?? null,
          ntc: cong?.ntc_mw ?? null,
        }
      })
      .sort((a, b) => {
        // sort by absolute spread (most congested first) or by chosen key
        const aVal = sortKey === 'diff' ? a.diffAbs : sortKey === 'util' ? a.util : a.ntc
        const bVal = sortKey === 'diff' ? b.diffAbs : sortKey === 'util' ? b.util : b.ntc
        const d2 = (aVal ?? (sortAsc ? Infinity : -Infinity)) - (bVal ?? (sortAsc ? Infinity : -Infinity))
        return sortAsc ? d2 : -d2
      })
  }, [divergence, congMap, sortKey, sortAsc])

  const toggleSort = (key: BorderSortKey) => {
    if (sortKey === key) setSortAsc((v) => !v)
    else { setSortKey(key); setSortAsc(false) }
  }

  const sortArrow = (key: BorderSortKey) => sortKey === key ? (sortAsc ? ' ▲' : ' ▼') : ''

  const headerBtn = (key: BorderSortKey, label: string) => (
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
        <span className="font-medium text-sm">Borders, {when}</span>
        <button onClick={onClose} aria-label="Close" className="text-muted-foreground hover:text-foreground">
          <X className="w-4 h-4" />
        </button>
      </div>

      <div className="flex-1 overflow-y-auto">
        <table className="w-full text-xs">
          <thead className="sticky top-0 bg-card border-b border-border">
            <tr>
              <th className="text-left px-4 py-1.5 font-normal text-muted-foreground">Border</th>
              {headerBtn('diff', 'Spread')}
              {headerBtn('util', 'NTC util')}
              {headerBtn('ntc', 'NTC MW')}
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => {
              const diffColor = r.diffAbs == null ? '#64748b' : r.diffAbs >= 30 ? '#f87171' : r.diffAbs >= 10 ? '#fbbf24' : '#4ade80'
              const utilColor = r.util == null ? '#64748b' : r.util >= 90 ? '#f87171' : r.util >= 70 ? '#fbbf24' : '#4ade80'
              return (
                <tr
                  key={`${r.from_zone}-${r.to_zone}`}
                  className="border-b border-border/40 hover:bg-secondary/50 cursor-pointer"
                  onClick={() => onSelect(r.from_zone, r.to_zone)}
                >
                  <td className="px-4 py-1.5 font-mono text-foreground whitespace-nowrap">
                    {r.from_zone} <span className="text-muted-foreground">→</span> {r.to_zone}
                  </td>
                  <td className="px-2 py-1.5 text-right font-medium" style={{ color: diffColor }}>
                    {r.diff != null ? `${r.diff > 0 ? '+' : ''}${r.diff.toFixed(1)} €` : '--'}
                  </td>
                  <td className="px-2 py-1.5 text-right" style={{ color: utilColor }}>
                    {r.util != null ? `${Math.min(r.util, 150).toFixed(0)}%` : '--'}
                  </td>
                  <td className="px-2 py-1.5 text-right text-muted-foreground">
                    {r.ntc != null ? `${r.ntc.toFixed(0)}` : '--'}
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>

      <div className="px-4 py-2 border-t border-border text-xs text-muted-foreground">
        Click a row to open border detail - spread color: green &lt;10, amber &lt;30, red 30+ EUR/MWh
      </div>
    </div>
  )
}
