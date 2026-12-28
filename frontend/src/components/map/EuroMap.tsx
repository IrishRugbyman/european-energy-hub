import L, { type Layer, type PathOptions, type LeafletMouseEvent } from 'leaflet'
import { MapContainer, Pane, useMap } from 'react-leaflet'
import { VectorBasemap } from '@/components/map/VectorBasemap'
import { useEffect, useRef, useState, type ReactNode, type MutableRefObject } from 'react'
import type { GeoJsonObject, Feature } from 'geojson'
import {
  computeCarbonIntensity,
  FUEL_PALETTE,
  CHOROPLETH_FILL_OPACITY,
  CHOROPLETH_STROKE,
  CHOROPLETH_STROKE_WIDTH,
  NO_PRICE_STROKE,
  NO_PRICE_DASH,
  hasNoPrice,
  isPriceMetric,
  zoneName,
  type MapMetric,
} from '@/lib/scales'
import type { PowerLatestRow, GenMapItem } from '@/lib/api'
import { placeLabels, type LabelBox } from '@/lib/mapLabels'
import { zoneLabel } from '@/lib/powerMetrics'
import { ZONE_CENTROIDS } from '@/lib/zoneGeo'


// MapMetric and isPriceMetric now live in lib/scales so they can be tested without
// Leaflet. Re-exported here because that is where consumers already import them from.
import { zoneColor } from '@/lib/zoneColor'

/** What the price map shows: one hour or a day's average, in colours that hold for the whole day. */
export interface PriceLayer {
  values: Record<string, number | null>
  color: (eur: number | null | undefined) => string
  /** The moment in words, for the tooltip. */
  when: string
  /** One hour rather than a day's average. */
  isHour: boolean
  /** Zones whose price is from an earlier day than the others, with that day in words. */
  older: Record<string, string>
}

const LOADING_FILL = '#1f2430'

/**
 * Full path style for one zone. Single source of truth for the initial render, the
 * data-change re-style, and the mouseout restore - those three drifted apart easily when
 * each built its own object, and a no-price zone losing its dashed stroke on mouseout
 * would have been exactly that kind of silent drift.
 */
function zoneStyle(
  zone: string,
  metric: MapMetric,
  power: PowerLatestRow | undefined,
  gen: GenMapItem | undefined,
  hydroVsAvg: number | null,
  isSelected: boolean,
  prices: PriceLayer | null,
): PathOptions {
  const noPrice = hasNoPrice(zone) && isPriceMetric(metric)
  return {
    fillColor: metric === 'price' && !noPrice
      ? prices ? prices.color(prices.values[zone]) : LOADING_FILL
      : zoneColor(metric, power, gen, hydroVsAvg, zone),
    fillOpacity: isSelected ? 0.95 : CHOROPLETH_FILL_OPACITY,
    color: isSelected ? '#38bdf8' : noPrice ? NO_PRICE_STROKE : CHOROPLETH_STROKE,
    weight: isSelected ? 2 : noPrice ? 1.5 : CHOROPLETH_STROKE_WIDTH,
    dashArray: noPrice ? NO_PRICE_DASH : undefined,
  }
}

function tooltipContent(
  zone: string,
  power: PowerLatestRow | undefined,
  gen: GenMapItem | undefined,
  metric: MapMetric,
  hydroVsAvg?: number | null,
  prices?: PriceLayer | null,
): string {
  const name = zoneName(zone)
  const noPrice = hasNoPrice(zone)
  const hourly = metric === 'price' && prices ? prices : null
  const eur = hourly ? hourly.values[zone] : power?.base_eur
  const price = eur != null ? `${eur.toFixed(0)} €/MWh` : null
  const re = gen?.renewable_pct != null ? `${gen.renewable_pct.toFixed(0)}% RE` : null

  const top3 = gen
    ? (([
        ['solar', gen.solar_mw], ['wind', gen.wind_mw], ['hydro', gen.hydro_mw],
        ['gas', gen.gas_mw], ['coal', gen.coal_mw], ['nuclear', gen.nuclear_mw],
        ['biomass', gen.biomass_mw], ['geothermal', gen.geothermal_mw],
        ['oil', gen.oil_mw], ['other', gen.other_mw],
      ] as [string, number | null][])
        .filter(([, v]) => v != null && v > 0)
        .sort((a, b) => (b[1] ?? 0) - (a[1] ?? 0))
        .slice(0, 3)
        .map(([fuel]) => {
          const color = FUEL_PALETTE[fuel] ?? '#6b7280'
          return `<span style="display:inline-block;width:8px;height:8px;background:${color};border-radius:2px;margin-right:2px;vertical-align:middle"></span>${fuel}`
        })
        .join(' '))
    : ''

  const metricExtra = (() => {
    // Say why the price is absent, not just that it is. "No data" would invite someone to
    // go hunting for a feed that does not exist.
    if (noPrice && isPriceMetric(metric)) {
      return '<span style="color:#a89ec9">No market price - EDF SEI island system, clears inside FR</span>'
    }
    switch (metric) {
      case 'range':
        return power?.day_range_eur != null ? `Range: ${power.day_range_eur.toFixed(0)} €` : ''
      case 'neg_hours':
        return power?.neg_hours != null ? `Neg hours: ${power.neg_hours}h` : ''
      case 'pct_rank':
        return power?.pct_rank_2yr != null ? `2yr rank: ${power.pct_rank_2yr.toFixed(0)}th pct` : ''
      case 'price': {
        if (hourly && eur == null) return `No price published for ${hourly.when}`
        if (hourly?.isHour) return hourly.when
        if (hourly?.older[zone]) return `Latest price is from ${hourly.older[zone]}`
        const delta = power?.vs_30d_pct
        return delta != null ? `${delta >= 0 ? '+' : ''}${delta.toFixed(1)}% vs 30d` : ''
      }
      case 'carbon_intensity': {
        const ci = computeCarbonIntensity(gen)
        return ci != null ? `Carbon: ${ci} gCO₂/kWh` : ''
      }
      case 'wind_cf': {
        const cf = gen?.wind_cf
        const inst = gen?.wind_installed_mw
        const actual = gen?.wind_mw
        if (cf == null) return ''
        const instStr = inst != null ? ` (${inst.toFixed(0)} MW installed)` : ''
        const actStr = actual != null ? `, ${actual.toFixed(0)} MW actual` : ''
        return `Wind CF: ${(cf * 100).toFixed(1)}%${actStr}${instStr}`
      }
      case 'solar_cf': {
        const cf = gen?.solar_cf
        const inst = gen?.solar_installed_mw
        const actual = gen?.solar_mw
        if (cf == null) return ''
        const instStr = inst != null ? ` (${inst.toFixed(0)} MW installed)` : ''
        const actStr = actual != null ? `, ${actual.toFixed(0)} MW actual` : ''
        return `Solar CF: ${(cf * 100).toFixed(1)}%${actStr}${instStr}`
      }
      case 'hydro_fill':
        return hydroVsAvg != null
          ? `Hydro: ${hydroVsAvg > 0 ? '+' : ''}${hydroVsAvg.toFixed(1)}% vs 5yr avg`
          : 'Hydro: no data'
      default: return ''
    }
  })()

  const summary = [price, re].filter(Boolean).join(' | ')
  const lines = [
    `<strong>${name}</strong>`,
    summary || null,
    metricExtra || null,
    top3 ? `<span style="font-size:10px">${top3}</span>` : null,
  ].filter(Boolean).join('<br/>')

  return `<div style="font-size:12px;line-height:1.6">${lines}</div>`
}

interface Props {
  powerByZone: Record<string, PowerLatestRow>
  genByZone: Record<string, GenMapItem>
  hydroByZone?: Record<string, number | null>
  selected: string | null
  onSelect: (zone: string | null) => void
  metric: MapMetric
  /** Null while the hourly prices load. */
  prices: PriceLayer | null
  children?: ReactNode
}

export function EuroMap({ powerByZone, genByZone, hydroByZone, selected, onSelect, metric, prices, children }: Props) {
  // The value takes the place of the country name; hovering still gives the full name.
  const named = metric === 'dominant_fuel'
  return (
    <MapContainer
      bounds={[[34.8, -10.5], [68, 30]]}
      zoomSnap={0.25}
      zoomDelta={0.5}
      style={{ height: '100%', width: '100%' }}
      zoomControl={true}
      attributionControl={true}
    >
      <VectorBasemap part="base" />
      <EuroChoroLayer
        powerByZone={powerByZone}
        genByZone={genByZone}
        hydroByZone={hydroByZone ?? {}}
        selected={selected}
        onSelect={onSelect}
        metric={metric}
        prices={prices}
      />
      {children}
      <Pane name="euro-labels" style={{ zIndex: 650, pointerEvents: 'none' }}>
        {named && <VectorBasemap part="labels" pane="euro-labels" />}
      </Pane>
    </MapContainer>
  )
}

function EuroChoroLayer({
  powerByZone,
  genByZone,
  hydroByZone,
  selected,
  onSelect,
  metric,
  prices,
}: {
  powerByZone: Record<string, PowerLatestRow>
  genByZone: Record<string, GenMapItem>
  hydroByZone: Record<string, number | null>
  selected: string | null
  onSelect: (zone: string | null) => void
  metric: MapMetric
  prices: PriceLayer | null
}) {
  const map = useMap()
  const [geoReady, setGeoReady] = useState(false)
  const onSelectRef = useRef(onSelect)
  const pricesRef = useRef<PriceLayer | null>(prices)
  useEffect(() => { onSelectRef.current = onSelect }, [onSelect])
  useEffect(() => { pricesRef.current = prices }, [prices])
  const geoRef = useRef<L.GeoJSON | null>(null)
  const selectedRef = useRef<string | null>(selected)
  const metricRef = useRef<MapMetric>(metric)
  const powerRef = useRef<Record<string, PowerLatestRow>>(powerByZone)
  const genRef = useRef<Record<string, GenMapItem>>(genByZone)
  const hydroRef = useRef<Record<string, number | null>>(hydroByZone)

  // The side panel takes room from the map, and Leaflet only follows window resizes by itself.
  useEffect(() => {
    const ro = new ResizeObserver(() => map.invalidateSize({ pan: false }))
    ro.observe(map.getContainer())
    return () => ro.disconnect()
  }, [map])

  useEffect(() => { selectedRef.current = selected }, [selected])
  useEffect(() => { metricRef.current = metric }, [metric])
  useEffect(() => { powerRef.current = powerByZone }, [powerByZone])
  useEffect(() => { genRef.current = genByZone }, [genByZone])
  useEffect(() => { hydroRef.current = hydroByZone }, [hydroByZone])

  useEffect(() => {
    let cancelled = false
    fetch('/geo/bidding_zones.geojson')
      .then((r) => r.json())
      .then((geo: GeoJsonObject) => {
        if (cancelled) return
        if (geoRef.current) map.removeLayer(geoRef.current)
        const layer = createLayer(geo, powerRef, genRef, hydroRef, selectedRef, metricRef, pricesRef, (z) => onSelectRef.current(z))
        layer.addTo(map)
        geoRef.current = layer
        setGeoReady(true)
      })
      .catch(console.error)
    return () => { cancelled = true }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  useEffect(() => {
    if (!geoRef.current) return
    geoRef.current.eachLayer((layer: Layer) => {
      // eslint-disable-next-line @typescript-eslint/no-explicit-any
      const f = (layer as any).feature as Feature
      const zone: string = f?.properties?.['zone'] ?? ''
      const dataZone: string = f?.properties?.['displayAs'] ?? zone
      ;(layer as L.Path).setStyle(
        zoneStyle(
          dataZone,
          metric,
          powerByZone[dataZone],
          genByZone[dataZone],
          hydroByZone[dataZone] ?? null,
          dataZone === selected,
          prices,
        ),
      )
    })
  }, [powerByZone, genByZone, hydroByZone, selected, metric, prices])

  // The value written on each zone that has room for it, placed again after every zoom.
  useEffect(() => {
    if (!geoReady || !geoRef.current) return
    const group = L.layerGroup().addTo(map)
    const draw = () => {
      group.clearLayers()
      const boxes: LabelBox[] = []
      const text: Record<string, string> = {}
      geoRef.current?.eachLayer((layer: Layer) => {
        const zone: string = (layer as L.Path & { feature?: Feature }).feature?.properties?.['zone'] ?? ''
        const at = ZONE_CENTROIDS[zone]
        const value = zoneLabel(metric, prices?.values[zone], powerByZone[zone], genByZone[zone], hydroByZone[zone])
        if (!at || value == null) return
        const label = metric === 'price' && prices?.older[zone] ? `${value}*` : value
        const b = (layer as L.Polygon).getBounds()
        const nw = map.latLngToLayerPoint(b.getNorthWest())
        const se = map.latLngToLayerPoint(b.getSouthEast())
        const { x, y } = map.latLngToLayerPoint(at)
        text[zone] = label
        boxes.push({ id: zone, x, y, w: label.length * 7 + 4, h: 15, area: (se.x - nw.x) * (se.y - nw.y) })
      })
      for (const zone of placeLabels(boxes)) {
        L.marker(ZONE_CENTROIDS[zone], {
          interactive: false,
          keyboard: false,
          pane: 'euro-labels',
          icon: L.divIcon({ className: 'zone-value', iconSize: [0, 0], html: `<span>${text[zone]}</span>` }),
        }).addTo(group)
      }
    }
    draw()
    map.on('zoomend', draw)
    return () => {
      map.off('zoomend', draw)
      group.remove()
    }
  }, [map, geoReady, metric, prices, powerByZone, genByZone, hydroByZone])

  return null
}

function createLayer(
  geo: GeoJsonObject,
  powerRef: MutableRefObject<Record<string, PowerLatestRow>>,
  genRef: MutableRefObject<Record<string, GenMapItem>>,
  hydroRef: MutableRefObject<Record<string, number | null>>,
  selectedRef: MutableRefObject<string | null>,
  metricRef: MutableRefObject<MapMetric>,
  pricesRef: MutableRefObject<PriceLayer | null>,
  onSelect: (zone: string | null) => void,
): L.GeoJSON {
  return L.geoJSON(geo, {
    style: (feature: Feature | undefined): PathOptions => {
      const zone = feature?.properties?.['zone'] ?? ''
      const dataZone = feature?.properties?.['displayAs'] ?? zone
      return zoneStyle(
        dataZone,
        metricRef.current,
        powerRef.current[dataZone],
        genRef.current[dataZone],
        hydroRef.current[dataZone] ?? null,
        dataZone === selectedRef.current,
        pricesRef.current,
      )
    },
    onEachFeature: (feature: Feature, layer: Layer) => {
      const zone = feature?.properties?.['zone'] ?? ''
      const dataZone = feature?.properties?.['displayAs'] ?? zone

      layer.on({
        click: (e: LeafletMouseEvent) => {
          L.DomEvent.stopPropagation(e)
          onSelect(dataZone === selectedRef.current ? null : dataZone)
        },
        mouseover: (e: LeafletMouseEvent) => {
          ;(e.target as L.Path).setStyle({ weight: 2, color: '#94a3b8' })
          // eslint-disable-next-line @typescript-eslint/no-explicit-any
          const m = (e.target as any)._map as L.Map
          L.popup({ closeButton: false })
            .setLatLng(e.latlng)
            .setContent(
              tooltipContent(zone, powerRef.current[dataZone], genRef.current[dataZone], metricRef.current, hydroRef.current[dataZone] ?? null, pricesRef.current),
            )
            .openOn(m)
        },
        mouseout: (e: LeafletMouseEvent) => {
          // Restore through zoneStyle so a no-price zone gets its dashed stroke back
          // rather than silently reverting to the ordinary solid one.
          ;(e.target as L.Path).setStyle(
            zoneStyle(
              dataZone,
              metricRef.current,
              powerRef.current[dataZone],
              genRef.current[dataZone],
              hydroRef.current[dataZone] ?? null,
              dataZone === selectedRef.current,
              pricesRef.current,
            ),
          )
          // eslint-disable-next-line @typescript-eslint/no-explicit-any
          ;(e.target as any)._map?.closePopup()
        },
      })
    },
  })
}
