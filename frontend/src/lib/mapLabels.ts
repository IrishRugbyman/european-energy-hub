export interface LabelBox {
  id: string
  /** Centre, in pixels. */
  x: number
  y: number
  w: number
  h: number
  /** Size of the area on screen, in square pixels: larger areas keep their label. */
  area: number
}

/** Which labels to draw so that none overlap and none sit on an area smaller than themselves. */
export function placeLabels(boxes: LabelBox[], gap = 2): Set<string> {
  const kept: LabelBox[] = []
  for (const b of [...boxes].sort((p, q) => q.area - p.area || p.id.localeCompare(q.id))) {
    if (b.area < b.w * b.h) continue
    const hit = kept.some(
      (k) => Math.abs(k.x - b.x) < (k.w + b.w) / 2 + gap && Math.abs(k.y - b.y) < (k.h + b.h) / 2 + gap,
    )
    if (!hit) kept.push(b)
  }
  return new Set(kept.map((b) => b.id))
}
