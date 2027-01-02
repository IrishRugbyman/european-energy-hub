// Words of the "outside yardstick" card on /track-record: the desk against the EnergyBench models.
import type { YardstickRow } from './api'

const ALPHA = 0.05

/** What a row proves, and nothing below the number of days a test needs. */
export function verdict(r: Pick<YardstickRow, 'n_days' | 'p_holm' | 'desk_mae' | 'mae'>, minDays: number): string {
  if (r.p_holm == null) return r.n_days < minDays ? `too early (${r.n_days} of ${minDays} days)` : 'test unavailable'
  if (r.p_holm >= ALPHA) return 'no proven difference'
  return r.desk_mae < r.mae ? 'desk better, proven' : 'desk worse, proven'
}

/** One sentence on where a desk model stands among the outside models (rows: best outside model first). */
export function standing(rows: YardstickRow[]): string {
  if (!rows.length) return ''
  const best = rows[0]
  const beaten = rows.filter((r) => r.desk_mae < r.mae).length
  const days = Math.max(...rows.map((r) => r.n_days))
  const first = rows.map((r) => r.first_day).sort()[0]
  const against = `${best.mae.toFixed(1)} €/MWh against the desk's ${best.desk_mae.toFixed(1)}`
  return (
    `Since ${first}, ${days} ${days === 1 ? 'day' : 'days'} to compare: this model has a lower average error than ` +
    `${beaten} of ${rows.length} EnergyBench models. The strongest of them, ${best.model}, is at ${against}, ` +
    `on the ${best.n_days === 1 ? 'one day' : `${best.n_days} days`} both forecast.`
  )
}
