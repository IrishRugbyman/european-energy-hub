import type { MetaResponse, SourceFreshness } from './api'

/** Pages that state how old their data is; same keys as `DATASETS` in backend analytics/freshness.py. */
export type DatasetKey =
  | 'gas'
  | 'power'
  | 'generation'
  | 'spreads'
  | 'prices'
  | 'imbalance'
  | 'hedge'
  | 'brief'
  | 'us-gas'
  | 'us-power'

export interface FreshnessNotice {
  /** Something the page shows as current is older than it should be. */
  warning: string | null
  /** The page is current except for some zones, which simply stop earlier. */
  note: string | null
}

const REFRESH_LIMIT_HOURS = 48

/** "11 Dec", with the year only when it is not the current one. */
export function shortDay(iso: string, now: Date): string {
  const d = new Date(`${iso.slice(0, 10)}T00:00:00Z`)
  return d.toLocaleDateString('en-GB', {
    day: 'numeric',
    month: 'short',
    timeZone: 'UTC',
    ...(d.getUTCFullYear() === now.getUTCFullYear() ? {} : { year: 'numeric' }),
  })
}

function staleText(s: SourceFreshness, now: Date): string {
  if (!s.latest) return `${s.label}: no data`
  return `${s.label}: latest is ${shortDay(s.latest, now)} (${s.age_days} days old)`
}

function behindText(s: SourceFreshness, now: Date): string {
  // zones that stop on the same day read as one item: "DK-1, DK-2 to 4 Nov"
  const byDay = new Map<string, string[]>()
  for (const z of [...s.behind].sort((a, b) => a.latest.localeCompare(b.latest))) {
    byDay.set(z.latest, [...(byDay.get(z.latest) ?? []), z.name])
  }
  const parts = [...byDay].map(([day, names]) => `${names.sort().join(', ')} to ${shortDay(day, now)}`)
  return `${s.label}: ${parts.join('; ')}`
}

/**
 * What a page must say about the age of its data. Judged on the dates of the data, not on when
 * the refresh job last ran: a job that runs on time and finds nothing new leaves old data too.
 */
export function freshnessNotice(
  meta: MetaResponse | undefined,
  dataset: DatasetKey,
  now: Date,
  /** Which of the page's sources the note is about: a price map need not mention old generation. */
  noteFor: (label: string) => boolean = () => true,
): FreshnessNotice {
  if (!meta) return { warning: null, note: null }
  const warnings: string[] = []

  const refreshed = meta.power_refreshed_at ?? meta.gas_refreshed_at
  const hours = refreshed ? (now.getTime() - new Date(refreshed).getTime()) / 3600000 : null
  if (hours != null && hours >= REFRESH_LIMIT_HOURS) {
    warnings.push(`The site has not been refreshed for ${Math.round(hours / 24)} days`)
  }
  const sources = meta.freshness.filter((s) => s.dataset === dataset)
  if (meta.freshness_error) warnings.push('The age of this data could not be checked')
  warnings.push(...sources.filter((s) => s.stale).map((s) => staleText(s, now)))

  const notes = sources.filter((s) => s.behind.length > 0 && noteFor(s.label)).map((s) => behindText(s, now))
  return {
    warning: warnings.length ? `${warnings.join('. ')}.` : null,
    note: notes.length ? `Earlier data for some zones. ${notes.join('. ')}.` : null,
  }
}

/** "TTF 16 Dec · Coal (monthly) 1 Oct": the last real value of each source of a page. */
export function dataDatesText(
  meta: MetaResponse | undefined,
  dataset: DatasetKey,
  now: Date,
): string | null {
  const parts = (meta?.freshness ?? [])
    .filter((s) => s.dataset === dataset && s.latest)
    .map((s) => `${s.label} ${shortDay(s.latest as string, now)}`)
  return parts.length ? parts.join(' · ') : null
}

/** The day most rows are on: the date to show for a map where each zone has its own latest day. */
export function mostCommonDay(days: (string | null | undefined)[]): string | null {
  const counts = new Map<string, number>()
  for (const d of days) if (d) counts.set(d, (counts.get(d) ?? 0) + 1)
  let best: string | null = null
  for (const [d, n] of counts) {
    const top = best === null ? 0 : (counts.get(best) as number)
    if (n > top || (n === top && best !== null && d > best)) best = d
  }
  return best
}
