import { deliveryTime, parseUtc } from './deliveryTime'

/** Bottom to top in the stacked generation charts. */
export const MIX_FUELS = ['wind', 'solar', 'hydro', 'nuclear', 'biomass', 'gas', 'oil', 'coal', 'geothermal', 'other'] as const
export type MixFuel = (typeof MIX_FUELS)[number]
export type Mix = { [K in MixFuel]?: number | null }

/** The fuels a row does not know: null is "not published", 0 is a real zero. */
export function unknownFuels(row: Mix): MixFuel[] {
  return MIX_FUELS.filter((f) => row[f] == null)
}

/**
 * One point of a stacked chart. With one fuel unknown the whole stack is left out: a stack drawn
 * without its wind reads as a collapse in generation, not as a missing figure.
 */
export function stackPoint(row: Mix): Record<MixFuel, number | null> {
  const whole = unknownFuels(row).length === 0
  return Object.fromEntries(MIX_FUELS.map((f) => [f, whole ? row[f]! : null])) as Record<MixFuel, number | null>
}

export interface GenDay {
  points: ({ t: number } & Record<MixFuel, number | null>)[]
  /** Fuels with hours not published on that day or after it. */
  unpublished: MixFuel[]
}

/** The hours of one delivery day, the day of the zone's fuel mix, and what is still to be published. */
export function genDayByHour(hourly: ({ ts: string } & Mix)[], day: string | null | undefined): GenDay {
  const rows = hourly
    .map((row) => {
      const t = parseUtc(row.ts)
      return { t, day: deliveryTime(t).day, row }
    })
    .sort((a, b) => a.t - b.t)
  const shown = day ?? rows.at(-1)?.day
  const unknown = new Set(rows.filter((r) => shown != null && r.day >= shown).flatMap((r) => unknownFuels(r.row)))
  return {
    points: rows.filter((r) => r.day === shown).map(({ t, row }) => ({ t, ...stackPoint(row) })),
    unpublished: MIX_FUELS.filter((f) => unknown.has(f)),
  }
}

/** Zones whose newest complete day is older than the day most zones show, oldest first. */
export function olderGenZones(zones: { zone: string; gen_date: string | null }[], shown: string | null): [string, string][] {
  if (!shown) return []
  return zones
    .filter((z): z is { zone: string; gen_date: string } => z.gen_date != null && z.gen_date < shown)
    .map((z): [string, string] => [z.zone, z.gen_date])
    .sort((a, b) => a[1].localeCompare(b[1]) || a[0].localeCompare(b[0]))
}
