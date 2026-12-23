/** Says that a panel failed to load. A panel that disappears reads as "nothing to show". */
export function PanelError({ error, title }: { error: unknown; title?: string }) {
  if (!error) return null
  const reason = error instanceof Error ? error.message : String(error)
  const text = (
    <p className="text-xs text-destructive" role="alert">
      This panel could not be loaded ({reason}). Reload the page to try again.
    </p>
  )
  if (!title) return text
  return (
    <div className="bg-card border border-border rounded-lg p-4 mb-4">
      <h2 className="text-sm font-semibold text-foreground mb-1">{title}</h2>
      {text}
    </div>
  )
}
