import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { api } from '@/lib/api'
import { dataDatesText, freshnessNotice, type DatasetKey } from '@/lib/freshness'
import { AlertTriangle, Info } from 'lucide-react'

interface Props {
  datasetKey: DatasetKey
  /** 'overlay': absolute bottom bar (for map pages). 'inline': top-of-content row (for scrollable pages). */
  variant?: 'overlay' | 'inline'
  /** Inline only: also list the last real date of every source, for series carried forward. */
  showDates?: boolean
  /** Overlay only: extra classes, for a page with something else at the bottom of the map. */
  className?: string
  /** Limits the note about zones that stop earlier to some sources. Warnings always show. */
  noteFor?: (label: string) => boolean
}

function useMeta() {
  return useQuery({ queryKey: ['meta'], queryFn: api.meta, staleTime: 15 * 60 * 1000 }).data
}

/** Says when the data behind a page is older than it should be (lib/freshness.ts). */
export function StaleBanner({ datasetKey, variant = 'overlay', showDates = false, className = '', noteFor }: Props) {
  const data = useMeta()
  const [now] = useState(() => new Date())
  const { warning, note } = freshnessNotice(data, datasetKey, now, noteFor)
  const dates = showDates ? dataDatesText(data, datasetKey, now) : null

  if (variant === 'inline') {
    return (
      <>
        {warning && (
          <div
            role="status"
            className="flex items-center gap-2 px-3 py-2 mb-4 bg-amber-950 border border-amber-800 rounded text-amber-300 text-xs"
          >
            <AlertTriangle className="w-3.5 h-3.5 flex-shrink-0" />
            {warning}
          </div>
        )}
        {note && (
          <div className="flex items-center gap-2 px-3 py-2 mb-4 bg-card border border-border rounded text-muted-foreground text-xs">
            <Info className="w-3.5 h-3.5 flex-shrink-0" />
            {note}
          </div>
        )}
        {dates && <p className="mb-4 text-xs text-muted-foreground">Latest values: {dates}</p>}
      </>
    )
  }

  const text = warning ?? note
  if (!text) return null
  return (
    <div
      role={warning ? 'status' : undefined}
      className={`absolute bottom-6 left-1/2 -translate-x-1/2 z-[1000] flex items-center gap-2 w-max max-w-[calc(100%-1.5rem)] sm:max-w-[calc(100%-22rem)] px-3 py-1.5 rounded-lg border text-xs shadow-lg ${
        warning
          ? 'bg-amber-950 border-amber-800 text-amber-300'
          : 'bg-card/90 backdrop-blur border-border text-muted-foreground'
      } ${className}`}
    >
      {warning ? (
        <AlertTriangle className="w-3.5 h-3.5 flex-shrink-0" />
      ) : (
        <Info className="w-3.5 h-3.5 flex-shrink-0" />
      )}
      {warning && note ? `${warning} ${note}` : text}
    </div>
  )
}
