import type { NuclearHeatCut, NuclearHeatRiskPlant } from '@/lib/api'
import { plantName } from '@/lib/hubCalls'

/** One EDF notice on one unit: its reduced periods joined, the lowest power kept. */
export interface CutRow {
  key: string
  unit: string
  start: string
  end: string
  available_mw: number
  nominal_mw: number | null
  inForce: boolean
}

export interface CutTotal {
  mw: number
  units: number
  plants: string[] // names, largest cut first
}

const open = (c: NuclearHeatCut, now: Date) => new Date(c.end_ts) > now
const started = (c: NuclearHeatCut, now: Date) => new Date(c.start_ts) <= now

/** "ST ALBAN 2" to "Saint-Alban 2". */
export function unitLabel(c: Pick<NuclearHeatCut, 'plant_code' | 'unit_name'>): string {
  const n = /(\d+)\s*$/.exec(c.unit_name)?.[1]
  return n ? `${plantName(c.plant_code)} ${n}` : plantName(c.plant_code)
}

/** What is held back at `now`. Two notices on one unit do not add up: the lowest power counts. */
export function cutNow(cuts: NuclearHeatCut[], now: Date): CutTotal {
  const byUnit = new Map<string, { plant: string; mw: number }>()
  for (const c of cuts) {
    if (!open(c, now) || !started(c, now)) continue
    const mw = c.nominal_mw === null ? 0 : Math.max(0, c.nominal_mw - c.available_mw)
    const seen = byUnit.get(c.unit_name)
    if (!seen || mw > seen.mw) byUnit.set(c.unit_name, { plant: c.plant_code, mw })
  }
  const byPlant = new Map<string, number>()
  for (const { plant, mw } of byUnit.values()) byPlant.set(plant, (byPlant.get(plant) ?? 0) + mw)
  const plants = [...byPlant].sort((a, b) => b[1] - a[1])
  return {
    mw: plants.reduce((s, [, mw]) => s + mw, 0),
    units: byUnit.size,
    plants: plants.map(([p]) => plantName(p)),
  }
}

/** Notices not over at `now`: those in force first, then by start. */
export function cutRows(cuts: NuclearHeatCut[], now: Date): CutRow[] {
  const rows = new Map<string, CutRow>()
  for (const c of cuts) {
    if (!open(c, now)) continue
    const key = `${c.notice_id}|${c.unit_name}`
    const r = rows.get(key)
    if (!r) {
      rows.set(key, {
        key,
        unit: unitLabel(c),
        start: c.start_ts,
        end: c.end_ts,
        available_mw: c.available_mw,
        nominal_mw: c.nominal_mw,
        inForce: started(c, now),
      })
      continue
    }
    if (c.start_ts < r.start) r.start = c.start_ts
    if (c.end_ts > r.end) r.end = c.end_ts
    r.available_mw = Math.min(r.available_mw, c.available_mw)
    r.inForce ||= started(c, now)
  }
  return [...rows.values()].sort(
    (a, b) => Number(b.inForce) - Number(a.inForce) || a.start.localeCompare(b.start) || a.unit.localeCompare(b.unit),
  )
}

const list = (names: string[], max = 3) =>
  names.length <= max ? names.join(', ') : `${names.slice(0, max).join(', ')} and ${names.length - max} more`

export const gw = (mw: number) => `${(mw / 1000).toFixed(1)} GW`

/** Short badge for the home page and the map; null when EDF has nothing in force or announced. */
export function cutBadge(cuts: NuclearHeatCut[], now: Date): { value: string; detail: string; inForce: boolean } | null {
  const t = cutNow(cuts, now)
  if (t.units > 0) return { value: `${gw(t.mw)} cut`, detail: list(t.plants), inForce: true }
  const next = cutRows(cuts, now)
  if (next.length === 0) return null
  return { value: 'Cut announced', detail: `${next[0].unit} from ${parisTime(next[0].start)}`, inForce: false }
}

/** One sentence on what EDF says, never "no cut" when its notices were not read. */
export function cutHeadline(cuts: NuclearHeatCut[], readAt: string | null, now: Date): string {
  if (readAt === null) return "EDF's notices could not be read at the last refresh, so a cut may be missing here."
  const t = cutNow(cuts, now)
  const later = cutRows(cuts, now).filter((r) => !r.inForce).length
  const more = later > 0 ? ` ${later} more announced.` : ''
  if (t.units > 0)
    return `${gw(t.mw)} held back now on ${t.units} unit${t.units > 1 ? 's' : ''}: ${list(t.plants)}.${more}`
  if (later > 0) return `No cut in force. ${later} announced.`
  return 'No cut in force or announced for the next seven days.'
}

/** "14 Jul 15:00", French time. */
export function parisTime(iso: string): string {
  const p = Object.fromEntries(
    new Intl.DateTimeFormat('en-GB', {
      timeZone: 'Europe/Paris', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit', hourCycle: 'h23',
    })
      .formatToParts(new Date(iso))
      .map((x) => [x.type, x.value]),
  )
  return `${p.day} ${p.month} ${p.hour}:${p.minute}`
}

/** The alert runs from May to September: outside, "normal" would read as a forecast. */
export function alertInSeason(obsDate: string | null): boolean {
  const m = obsDate ? Number(obsDate.slice(5, 7)) : 0
  return m >= 5 && m <= 9
}

/** Season of the whole panel. With no reading at any plant, today's date decides, so a failed fetch
 *  in July does not read "Off until May". */
export function panelInSeason(obsDates: (string | null)[], now: Date): boolean {
  const read = obsDates.filter((d) => d !== null)
  return read.length > 0 ? read.some(alertInSeason) : alertInSeason(now.toISOString())
}

/** How the alert did at one plant in past summers. */
export function pastAlertText(p: Pick<NuclearHeatRiskPlant, 'n_cut' | 'n_alert' | 'n_hit'>): string | null {
  if (p.n_cut === null || p.n_alert === null || p.n_hit === null) return null
  const caught = p.n_cut === 0 ? 'no cut' : `${p.n_hit} of ${p.n_cut} days with a cut had an alert`
  const right = p.n_alert === 0 ? 'no alert' : `${Math.round((p.n_hit / p.n_alert) * 100)}% of alerts right`
  return `Past summers: ${caught}, ${right}`
}
