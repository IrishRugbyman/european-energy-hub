import { useEffect } from 'react'
import { useMap } from 'react-leaflet'
import type { Layer } from 'leaflet'
import { loadBasemapStyle, type BasemapPart } from '@/lib/basemap'

/**
 * MapLibre vector basemap mounted as a Leaflet layer (the CARTO raster replacement, see
 * lib/basemap.ts). A layer swap, not a migration: the choropleths, tooltips and click
 * handlers stay on Leaflet.
 *
 * Use twice per map: `<VectorBasemap part="base" />` directly under MapContainer, and
 * `<VectorBasemap part="labels" pane="..." />` for the place names above the overlay.
 * maplibre-gl (~800 kB) is imported dynamically so only map routes pay for it.
 */
export function VectorBasemap({ part, pane }: { part: BasemapPart; pane?: string }) {
  const map = useMap()

  useEffect(() => {
    let layer: Layer | null = null
    let cancelled = false

    void (async () => {
      try {
        const [{ maplibreGL }, style] = await Promise.all([
          import('@maplibre/maplibre-gl-leaflet'),
          loadBasemapStyle(part),
        ])
        // the map can unmount while those are in flight; adding to a torn-down map throws
        if (cancelled) return
        layer = maplibreGL({ style, interactive: false, ...(pane ? { pane } : {}) }) as unknown as Layer
        layer.addTo(map)
        // No attribution here: both providers declare it in their TileJSON and maplibre
        // propagates it to Leaflet's control, so it always names who actually served.
      } catch (err) {
        console.error(`[basemap] ${part} layer failed to load`, err)
      }
    })()

    return () => {
      cancelled = true
      if (layer) map.removeLayer(layer)
    }
  }, [map, part, pane])

  return null
}
