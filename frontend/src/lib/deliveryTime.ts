/**
 * Hourly series on the European delivery day.
 *
 * The API sends UTC timestamps in three spellings ("2026-12-28 20:45:00" with no zone,
 * "...+00", ISO with "Z"). `new Date()` reads the first one in the visitor's own timezone, so
 * the same price landed on a different hour in Paris and in London. Everything here goes through
 * `parseUtc`, and is grouped on the CET/CEST day the power auction clears on, as the backend does.
 */
export const DELIVERY_TZ = 'Europe/Berlin'

export interface HourlyPrice {
  ts: string
  price_eur_mwh: number | null
}

/** Epoch ms of an API timestamp, always read as UTC. NaN when it is not a timestamp. */
export function parseUtc(ts: string): number {
  const iso = ts.trim().replace(' ', 'T')
  if (/Z$/i.test(iso)) return Date.parse(iso)
  const offset = /([+-]\d{2})(?::?(\d{2}))?$/.exec(iso.slice(10))
  if (!offset) return Date.parse(`${iso}Z`)
  return Date.parse(`${iso.slice(0, iso.length - offset[0].length)}${offset[1]}:${offset[2] ?? '00'}`)
}

const PARTS = new Intl.DateTimeFormat('en-GB', {
  timeZone: DELIVERY_TZ,
  year: 'numeric',
  month: '2-digit',
  day: '2-digit',
  hour: '2-digit',
  minute: '2-digit',
  hourCycle: 'h23',
})

export interface LocalTime {
  /** Delivery day, YYYY-MM-DD. */
  day: string
  hour: number
  minute: number
}

export function deliveryTime(ms: number): LocalTime {
  const p: Record<string, string> = {}
  for (const { type, value } of PARTS.formatToParts(ms)) p[type] = value
  return { day: `${p.year}-${p.month}-${p.day}`, hour: Number(p.hour), minute: Number(p.minute) }
}

const pad = (n: number) => String(n).padStart(2, '0')

/** "18:00" on the delivery clock. */
export function clockLabel(ms: number): string {
  const t = deliveryTime(ms)
  return `${pad(t.hour)}:${pad(t.minute)}`
}

/** "Tue 29 Dec" for a YYYY-MM-DD day. */
export function dayLabel(day: string): string {
  return new Date(`${day}T12:00:00Z`)
    .toLocaleDateString('en-GB', { weekday: 'short', day: 'numeric', month: 'short', timeZone: 'UTC' })
    .replace(',', '')
}

export interface HeatmapRow {
  day: string
  /** 24 clock hours. The repeated hour of the autumn change is averaged, the skipped one is null. */
  cells: (number | null)[]
}

/** Mean price per clock hour for the last `days` delivery days, newest first. */
export function buildPriceHeatmap(hourly: HourlyPrice[], days = 8): HeatmapRow[] {
  const byDay = new Map<string, number[][]>()
  for (const pt of hourly) {
    if (pt.price_eur_mwh == null) continue
    const { day, hour } = deliveryTime(parseUtc(pt.ts))
    if (!byDay.has(day)) byDay.set(day, Array.from({ length: 24 }, () => []))
    byDay.get(day)![hour].push(pt.price_eur_mwh)
  }
  return [...byDay.keys()]
    .sort()
    .slice(-days)
    .reverse()
    .map((day) => ({
      day,
      cells: byDay.get(day)!.map((v) => (v.length ? v.reduce((s, x) => s + x, 0) / v.length : null)),
    }))
}

export interface TimePoint<T> {
  t: number
  day: string
  row: T
}

/** The rows of the last `n` delivery days that have data, however old they are. */
export function lastDeliveryDays<T extends { ts: string }>(rows: T[], n: number): TimePoint<T>[] {
  const pts = rows.map((row) => {
    const t = parseUtc(row.ts)
    return { t, day: deliveryTime(t).day, row }
  })
  const keep = new Set([...new Set(pts.map((p) => p.day))].sort().slice(-n))
  return pts.filter((p) => keep.has(p.day)).sort((a, b) => a.t - b.t)
}

/** The instants in a series that fall on every `step`th full hour of the delivery clock. */
export function hourTicks(points: { t: number }[], step: number): number[] {
  return points
    .filter(({ t }) => {
      const { hour, minute } = deliveryTime(t)
      return minute === 0 && hour % step === 0
    })
    .map((p) => p.t)
}
