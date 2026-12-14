import type { UsStorageResponse } from './api'

type Deviations = Pick<UsStorageResponse, 'vs_avg5_pct' | 'eu_vs_avg5_pp' | 'eu_gas_day'>

/** "16.6pp below", "5.9% above" or "in line with": the sign lives in the word, never twice. */
function side(v: number, unit: string): string {
  const size = Math.abs(v).toFixed(1)
  if (size === '0.0') return 'in line with'
  return `${size}${unit} ${v > 0 ? 'above' : 'below'}`
}

/**
 * EU against US storage, each measured from its own 5-year average. The flow reading is added only
 * when the two sides support it (EU short, US long). Empty when there is no EU figure.
 */
export function transatlanticStorageText(d: Deviations): string {
  if (d.eu_vs_avg5_pp == null) return ''
  const eu = side(d.eu_vs_avg5_pp, 'pp')
  const us = side(d.vs_avg5_pct, '%')
  const day = d.eu_gas_day ? ` (${d.eu_gas_day})` : ''
  const euShortUsLong = eu.endsWith('below') && us.endsWith('above')
  const reading = euShortUsLong ? ', a gap that favours LNG flowing from the US to Europe' : ''
  return `EU storage is ${eu} its 5yr average${day} while US storage is ${us} its own${reading}.`
}
