/** Wording of the provenance line under a frozen model panel (see components/FrozenStamp). */
export type FrozenKind = 'signal' | 'research'

/** `built_at` is a UTC timestamp, `as_of` a date; only the date part of `built_at` is shown. */
export function frozenStampText(
  kind: FrozenKind,
  asOf?: string | null,
  builtAt?: string | null,
): string | null {
  const built = builtAt ? builtAt.slice(0, 10) : null
  if (!asOf && !built) return null
  if (kind === 'signal') {
    return `as of ${asOf ?? built}${built ? `, fitted ${built}` : ''}`
  }
  return `frozen research, built ${built ?? asOf}${asOf ? `, data to ${asOf}` : ''}`
}
