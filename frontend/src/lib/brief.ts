/** Display logic of the daily brief (no React: unit-tested). */
import type { BriefMove, BriefReading, BriefText } from '@/lib/api'
import { callText } from '@/lib/hubCalls'

/** Pages a move can link to. A page the site does not have falls back to the power map. */
const PAGES = ['/power', '/spreads', '/prices', '/gas'] as const
export type BriefPage = (typeof PAGES)[number]

export function movePage(to: string): BriefPage {
  return PAGES.find((p) => p === to) ?? '/power'
}

/** "Friday 1 January", from an ISO day. */
export function longDay(iso: string): string {
  const d = new Date(`${iso.slice(0, 10)}T00:00:00Z`)
  const part = (o: Intl.DateTimeFormatOptions) => d.toLocaleDateString('en-GB', { ...o, timeZone: 'UTC' })
  return `${part({ weekday: 'long' })} ${d.getUTCDate()} ${part({ month: 'long' })}`
}

/** How a move compares with the past ones of the same series, as a count anyone can read. */
export function unusualText(m: Pick<BriefMove, 'beats' | 'n'>): string {
  if (m.beats === null || m.n === null) return 'too little history'
  return `more unusual than ${m.beats} of ${m.n}`
}

/** Who wrote the text. */
export function writtenBy(t: Pick<BriefText, 'source' | 'model'>): string {
  return t.source === 'model'
    ? `Worded by ${t.model ?? 'a language model'} from the figures below; every number, date and direction was checked against them.`
    : 'Put together by rule from the figures below, without a language model.'
}

/** A zone's open call, in words. */
export function openCall(r: BriefReading): string {
  if (r.direction === null || r.target_date === null) return 'no open call'
  if (r.direction === 'none') return `no call for ${longDay(r.target_date)}`
  return `${callText(r.direction)} for ${longDay(r.target_date)}`
}

/** Hits as a count: a month holds too few calls for a percentage. */
export function hitCount(rate: number | null, n: number): string {
  return rate === null || n === 0 ? '-' : `${Math.round(rate * n)} of ${n}`
}
