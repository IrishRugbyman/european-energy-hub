import { frozenStampText, type FrozenKind } from '@/lib/frozenStamp'

interface Props {
  asOf?: string | null
  builtAt?: string | null
  /** 'signal': a live-signal panel ("as of"); 'research': a frozen backtest or factor test. */
  kind?: FrozenKind
}

/** Provenance line for a result that the refresh job fitted once and the API replays. */
export function FrozenStamp({ asOf, builtAt, kind = 'research' }: Props) {
  const text = frozenStampText(kind, asOf, builtAt)
  if (!text) return null
  return (
    <p className="text-[10px] text-muted-foreground mb-2" data-testid="frozen-stamp">
      {text}
    </p>
  )
}
