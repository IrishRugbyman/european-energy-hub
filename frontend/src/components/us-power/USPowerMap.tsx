import L from 'leaflet'
import { MapContainer, Pane, useMap } from 'react-leaflet'
import { VectorBasemap } from '@/components/map/VectorBasemap'
import { useEffect, useRef } from 'react'
import type { GeoJsonObject } from 'geojson'
import type { UsPowerRegionLatest } from '@/lib/api'


import { computeRePct, resolveColor, type UsPowerColorMode } from '@/lib/usPowerScales'

interface Props {
  regions: UsPowerRegionLatest[]
  selected: string | null
  onSelect: (region: string | null) => void
  colorMode: UsPowerColorMode
}

export function USPowerMap({ regions, selected, onSelect, colorMode }: Props) {
  const byRegion: Record<string, UsPowerRegionLatest> = {}
  for (const r of regions) byRegion[r.region] = r

  return (
    <MapContainer
      center={[39, -96]}
      zoom={4}
      style={{ height: '100%', width: '100%' }}
      zoomControl={true}
      attributionControl={true}
    >
      <VectorBasemap part="base" />
      {Object.keys(byRegion).length > 0 && (
        <USPowerChoroLayer
          byRegion={byRegion}
          selected={selected}
          onSelect={onSelect}
          colorMode={colorMode}
        />
      )}
      <Pane name="labels" style={{ zIndex: 650, pointerEvents: 'none' }}>
        <VectorBasemap part="labels" pane="labels" />
      </Pane>
    </MapContainer>
  )
}

function tooltipHtml(region: UsPowerRegionLatest): string {
  const rePct = computeRePct(region)
  const lines = [
    `<strong>${region.region_name}</strong> (${region.region})`,
    `NG: ${region.ng_pct.toFixed(1)}%  &bull;  RE: ${rePct.toFixed(1)}%`,
    `Total: ${(region.total_mwh / 1000).toFixed(1)}k MWh/h`,
  ]
  return lines.join('<br>')
}

function USPowerChoroLayer({
  byRegion,
  selected,
  onSelect,
  colorMode,
}: {
  byRegion: Record<string, UsPowerRegionLatest>
  selected: string | null
  onSelect: (region: string | null) => void
  colorMode: UsPowerColorMode
}) {
  const map = useMap()
  const geoRef = useRef<L.GeoJSON | null>(null)
  const selectedRef = useRef<string | null>(selected)

  useEffect(() => {
    selectedRef.current = selected
  }, [selected])

  useEffect(() => {
    let cancelled = false
    fetch('/geo/us_power_regions.geojson')
      .then((r) => r.json())
      .then((geojson: GeoJsonObject) => {
        if (cancelled) return
        const layer = L.geoJSON(geojson, {
          style: (feature) => {
            const region: string = feature?.properties?.region ?? ''
            const row = byRegion[region]
            const color = resolveColor(row, colorMode)
            const isSelected = selectedRef.current === region
            return {
              fillColor: color,
              fillOpacity: isSelected ? 1.0 : 0.82,
              color: isSelected ? '#f8fafc' : '#0f172a',
              weight: isSelected ? 2 : 0.5,
            }
          },
          onEachFeature: (feature, lyr) => {
            const region: string = feature?.properties?.region ?? ''
            const row = byRegion[region]
            if (row) {
              lyr.bindTooltip(tooltipHtml(row), { sticky: true })
            } else {
              lyr.bindTooltip(`<strong>${feature?.properties?.region_name ?? region}</strong><br>no data`, { sticky: true })
            }

            lyr.on('click', () => {
              const was = selectedRef.current
              const next = was === region ? null : region
              selectedRef.current = next
              onSelect(next)
              ;(geoRef.current as L.GeoJSON | null)?.eachLayer((l) => {
                const f = (l as L.Path & { feature?: GeoJSON.Feature }).feature
                const r: string = f?.properties?.region ?? ''
                const data = byRegion[r]
                const col = resolveColor(data, colorMode)
                const sel = next === r
                ;(l as L.Path).setStyle({
                  fillColor: col,
                  fillOpacity: sel ? 1.0 : 0.82,
                  color: sel ? '#f8fafc' : '#0f172a',
                  weight: sel ? 2 : 0.5,
                })
              })
            })
          },
        })
        geoRef.current = layer
        layer.addTo(map)
      })
    return () => {
      cancelled = true
      if (geoRef.current) {
        geoRef.current.remove()
        geoRef.current = null
      }
    }
  }, [map, byRegion, onSelect, colorMode])

  useEffect(() => {
    if (!geoRef.current) return
    geoRef.current.eachLayer((l) => {
      const f = (l as L.Path & { feature?: GeoJSON.Feature }).feature
      const region: string = f?.properties?.region ?? ''
      const row = byRegion[region]
      const color = resolveColor(row, colorMode)
      const isSelected = selected === region
      ;(l as L.Path).setStyle({
        fillColor: color,
        fillOpacity: isSelected ? 1.0 : 0.82,
        color: isSelected ? '#f8fafc' : '#0f172a',
        weight: isSelected ? 2 : 0.5,
      })
    })
  }, [selected, byRegion, colorMode])

  return null
}
