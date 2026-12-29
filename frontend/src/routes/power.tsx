import { createFileRoute, useNavigate } from '@tanstack/react-router'
import { useQuery } from '@tanstack/react-query'
import { useCallback, useEffect, useMemo, useState } from 'react'
import { api, type PowerLatestRow, type GenMapItem, type EuCfLatestResponse, type NuclearHeatRiskResponse, type HydroMapResponse } from '@/lib/api'
import { EuroMap, type PriceLayer } from '@/components/map/EuroMap'
import { UnifiedZonePanel } from '@/components/map/UnifiedZonePanel'
import { BorderPanel } from '@/components/power/BorderPanel'
import { BordersTable } from '@/components/power/BordersTable'
import { InterconnectionLayer, type BorderKey, type InterconnMode } from '@/components/power/InterconnectionLayer'
import { TimeBar } from '@/components/power/TimeBar'
import { ZoneTable } from '@/components/power/ZoneTable'
import { StaleBanner } from '@/components/StaleBanner'
import { widestBorder } from '@/lib/borders'
import { clockLabel, dayLabel, deliveryTime, parseUtc } from '@/lib/deliveryTime'
import { mostCommonDay, shortDay } from '@/lib/freshness'
import { olderGenZones } from '@/lib/genMix'
import { cutBadge } from '@/lib/heatCuts'
import { GEN_METRICS, METRIC_CONFIG, PRICE_METRICS } from '@/lib/powerMetrics'
import { powerSearch, type PowerSearch } from '@/lib/powerSearch'
import { divergenceAt, formatAt, median, medianCurve, parseAt, priceDays, priceScale, pricesAt, scaleForDay, type Moment } from '@/lib/priceView'
import { computeCarbonIntensity, isPriceMetric, NO_PRICE_FILL, NO_PRICE_STROKE, priceDeltaColor, ZONE_TO_HYDRO_COUNTRY, zoneName, type MapMetric } from '@/lib/scales'

export const Route = createFileRoute('/power')({
  validateSearch: powerSearch,
  component: PowerPage,
})

/** The maps of the daily fuel mix. */
const hasDailyMix = (m: MapMetric) => m === 'renewable' || m === 'dominant_fuel' || m === 'carbon_intensity'

const UTILIZATION_LEGEND = [
  { label: '> 100%',  color: '#7f1d1d' },
  { label: '90-100%', color: '#b91c1c' },
  { label: '80-90%',  color: '#d97706' },
  { label: '60-80%',  color: '#ca8a04' },
  { label: '40-60%',  color: '#65a30d' },
  { label: '20-40%',  color: '#16a34a' },
  { label: '< 20%',   color: '#15803d' },
  { label: 'no data', color: '#374151' },
]

const DIVERGENCE_LEGEND = [
  { label: '> 40 €/MWh',  color: '#7f1d1d' },
  { label: '20-40 €/MWh', color: '#b91c1c' },
  { label: '10-20 €/MWh', color: '#d97706' },
  { label: '5-10 €/MWh',  color: '#ca8a04' },
  { label: '< 5 €/MWh',   color: '#374151' },
]

/** How long the hour must stand still before it goes into the address (browsers limit how often it may change). */
const URL_DELAY_MS = 400

type SideTable = 'zones' | 'borders'

function cfRankColor(rank: number | null, type: 'wind' | 'solar'): string {
  if (rank == null) return '#64748b'
  if (type === 'wind') {
    if (rank <= 15) return '#f87171'    // low wind - bearish for RE, bullish for prices
    if (rank >= 85) return '#4ade80'    // high wind
    return '#64748b'
  } else {
    if (rank <= 15) return '#94a3b8'
    if (rank >= 85) return '#fbbf24'    // high solar - bright yellow
    return '#64748b'
  }
}

function PowerPage() {
  const search = Route.useSearch()
  const navigate = useNavigate({ from: Route.fullPath })
  const { date: urlDate, zone: selectedZone = null, vs = null, metric = 'price' } = search
  const [selectedBorder, setSelectedBorder] = useState<BorderKey | null>(null)
  const [table, setTable] = useState<SideTable | null>(null)
  const [lines, setLines] = useState<InterconnMode | null>(null)
  // The hour moves here first and reaches the address when it settles.
  const [at, setAt] = useState(search.at)

  // A new view goes into the history (Back closes a zone); a change of the same view replaces it.
  const patch = useCallback(
    (p: Partial<PowerSearch>, replace = true) => void navigate({ search: (prev) => ({ ...prev, ...p }), replace }),
    [navigate],
  )
  useEffect(() => {
    if (at === search.at) return
    const id = setTimeout(() => patch({ at }), URL_DELAY_MS)
    return () => clearTimeout(id)
  }, [at, search.at, patch])

  const { data: powerData, isLoading: powerLoading, error: powerError } = useQuery({
    queryKey: ['power-map'],
    queryFn: api.powerMap,
  })
  const { data: hourly, isPending: hourlyPending } = useQuery({
    queryKey: ['power-hourly-map'],
    queryFn: api.powerHourlyMap,
    staleTime: 15 * 60 * 1000,
  })
  const { data: genData } = useQuery({
    queryKey: ['gen-map', urlDate ?? 'latest'],
    queryFn: () => api.genMap(urlDate),
    staleTime: 15 * 60 * 1000,
  })
  const needBorders = lines !== null || selectedBorder !== null || table === 'borders'
  const { data: congestionData } = useQuery({
    queryKey: ['power-congestion'],
    queryFn: api.powerCongestion,
    staleTime: 15 * 60 * 1000,
    enabled: needBorders,
  })
  const { data: flowsData } = useQuery({
    queryKey: ['flows'],
    queryFn: api.flows,
    staleTime: 15 * 60 * 1000,
    enabled: needBorders,
  })
  const { data: divergenceData } = useQuery({
    queryKey: ['power-divergence'],
    queryFn: api.powerDivergence,
    staleTime: 15 * 60 * 1000,
  })
  const { data: cfData } = useQuery({
    queryKey: ['gen-eu-cf-latest'],
    queryFn: api.genEuCfLatest,
    staleTime: 6 * 60 * 60 * 1000,
  })
  const { data: cfMapData } = useQuery({
    queryKey: ['power-cf-map'],
    queryFn: api.powerCfMap,
    staleTime: 6 * 60 * 60 * 1000,
    enabled: metric === 'wind_cf' || metric === 'solar_cf',
  })
  const { data: heatRiskData } = useQuery<NuclearHeatRiskResponse>({
    queryKey: ['gen-heat-risk'],
    queryFn: api.genHeatRisk,
    staleTime: 60 * 60 * 1000,
    refetchOnWindowFocus: false,
  })
  const nuclearCut = heatRiskData ? cutBadge(heatRiskData.cuts, new Date()) : null
  const { data: hydroData } = useQuery<HydroMapResponse>({
    queryKey: ['hydro-map'],
    queryFn: api.hydroMap,
    staleTime: 60 * 60 * 1000,
    enabled: metric === 'hydro_fill',
  })

  const powerByZone = useMemo(() => {
    const m: Record<string, PowerLatestRow> = {}
    for (const r of powerData?.rows ?? []) m[r.zone] = r
    return m
  }, [powerData])

  const genByZone = useMemo(() => {
    const genByZone: Record<string, GenMapItem> = {}
    for (const z of genData?.zones ?? []) genByZone[z.zone] = { ...z }

    // Merge CF data into genByZone for wind_cf / solar_cf map modes
    if (cfMapData?.rows) {
      for (const r of cfMapData.rows) {
        if (!genByZone[r.zone]) {
          genByZone[r.zone] = {
            zone: r.zone, gen_date: r.gen_date, renewable_pct: null,
            solar_mw: r.solar_mw, wind_mw: r.wind_mw, hydro_mw: null,
            gas_mw: null, coal_mw: null, nuclear_mw: null, biomass_mw: null,
            geothermal_mw: null, oil_mw: null, other_mw: null, total_mw: null,
            wind_cf: r.wind_cf, solar_cf: r.solar_cf,
            wind_installed_mw: r.wind_installed_mw, solar_installed_mw: r.solar_installed_mw,
          }
        } else {
          genByZone[r.zone].wind_cf = r.wind_cf
          genByZone[r.zone].solar_cf = r.solar_cf
          genByZone[r.zone].wind_installed_mw = r.wind_installed_mw
          genByZone[r.zone].solar_installed_mw = r.solar_installed_mw
        }
      }
    }
    return genByZone
  }, [genData, cfMapData])

  const hydroByZone = useMemo(() => {
    // Expand country-level hydro data to zone level using ZONE_TO_HYDRO_COUNTRY
    const hydroByCountry: Record<string, number | null> = {}
    for (const c of hydroData?.countries ?? []) {
      hydroByCountry[c.country] = c.vs_avg5_pct ?? null
    }
    const hydroByZone: Record<string, number | null> = {}
    for (const [zone, country] of Object.entries(ZONE_TO_HYDRO_COUNTRY)) {
      hydroByZone[zone] = hydroByCountry[country] ?? null
    }
    return hydroByZone
  }, [hydroData])

  // --- the moment on the price map
  const days = useMemo(() => (hourly ? priceDays(hourly) : []), [hourly])
  const moment = useMemo(() => (hourly ? parseAt(at, days, hourly.hours) : null), [hourly, at, days])
  const priceDate = mostCommonDay((powerData?.rows ?? []).map((r) => r.price_date))
  const shownDay = moment?.day
  const scale = useMemo(() => {
    if (hourly && shownDay) return scaleForDay(hourly, shownDay)
    return priceScale((powerData?.rows ?? []).map((r) => r.base_eur).filter((v): v is number => v != null))
  }, [hourly, shownDay, powerData])
  const curve = useMemo(() => (hourly && shownDay ? medianCurve(hourly, shownDay) : []), [hourly, shownDay])
  const prices = useMemo<PriceLayer | null>(() => {
    if (hourlyPending || (!hourly && !powerData)) return null
    if (!hourly || !moment) {
      const rows = powerData?.rows ?? []
      const values = Object.fromEntries(rows.map((r) => [r.zone, r.base_eur]))
      const older = Object.fromEntries(
        rows.filter((r) => priceDate && r.price_date < priceDate).map((r) => [r.zone, dayLabel(r.price_date)]),
      )
      return { values, color: scale.color, when: priceDate ? dayLabel(priceDate) : 'latest day', isHour: false, older }
    }
    const day = dayLabel(moment.day.day)
    if (moment.step == null) {
      const values = pricesAt(hourly, moment)
      const older: Record<string, string> = {}
      // Great Britain's index is only known after delivery: show its last day, marked as older.
      for (const r of powerData?.rows ?? []) {
        if (values[r.zone] != null || r.base_eur == null || r.price_date >= moment.day.day) continue
        values[r.zone] = r.base_eur
        older[r.zone] = dayLabel(r.price_date)
      }
      return { values, color: scale.color, when: day, isHour: false, older }
    }
    const t = parseUtc(hourly.hours[moment.day.idx[moment.step]])
    return {
      values: pricesAt(hourly, moment),
      color: scale.color,
      when: `${day}, ${clockLabel(t)}-${clockLabel(t + 3600e3)} CET`,
      isHour: true,
      older: {},
    }
  }, [hourly, hourlyPending, moment, powerData, priceDate, scale])

  const onMoment = useCallback(
    (m: Moment) => { if (hourly) setAt(formatAt(m, days, hourly.hours)) },
    [hourly, days],
  )

  const borderRows = useMemo(
    () => (prices ? divergenceAt(divergenceData?.rows ?? [], prices.values) : divergenceData?.rows ?? []),
    [divergenceData, prices],
  )
  const widest = useMemo(() => widestBorder(borderRows), [borderRows])
  const medianPrice = prices ? median(Object.entries(prices.values).filter(([z]) => !prices.older[z]).map(([, v]) => v)) : null
  const olderZones = metric === 'price' ? Object.entries(prices?.older ?? {}) : []

  const withGenData = (genData?.zones ?? []).filter((z) => z.renewable_pct != null && z.total_mw != null && z.total_mw > 0)
  const totalMW = withGenData.reduce((s, z) => s + (z.total_mw ?? 0), 0)
  const weightedRE = totalMW > 0
    ? withGenData.reduce((s, z) => s + (z.renewable_pct ?? 0) * (z.total_mw ?? 0), 0) / totalMW
    : null
  const zonesWithCI = withGenData.map((z) => ({ ci: computeCarbonIntensity(z), mw: z.total_mw ?? 0 })).filter((z) => z.ci != null)
  const ciTotalMW = zonesWithCI.reduce((s, z) => s + z.mw, 0)
  const weightedCI = ciTotalMW > 0
    ? Math.round(zonesWithCI.reduce((s, z) => s + (z.ci ?? 0) * z.mw, 0) / ciTotalMW)
    : null
  const genDate = mostCommonDay((genData?.zones ?? []).map((z) => z.gen_date))
  const olderGen = hasDailyMix(metric) && !urlDate ? olderGenZones(genData?.zones ?? [], genDate) : []
  const minDate = genData?.min_date ?? undefined
  const maxDate = genData?.max_date ?? undefined
  const isHistorical = !!urlDate && urlDate !== maxDate
  const isGenMetric = !isPriceMetric(metric)
  // The day the map really shows: prices are for tomorrow, generation runs a day or two behind.
  const genShown = metric === 'hydro_fill' ? mostCommonDay((hydroData?.countries ?? []).map((c) => c.week_date))
    : metric === 'wind_cf' || metric === 'solar_cf' ? cfMapData?.gen_date ?? null
    : genDate
  const when = metric === 'price' ? prices?.when ?? '' : (isGenMetric ? genShown : priceDate) ? dayLabel((isGenMetric ? genShown : priceDate) as string) : ''
  // Only the daily generation maps go back in time.
  const hasDatePicker = hasDailyMix(metric)

  function setMetric(m: MapMetric) {
    if (!isPriceMetric(m)) setAt(undefined)
    patch({ metric: m === 'price' ? undefined : m, ...(isPriceMetric(m) ? {} : { at: undefined }) })
  }
  function selectZone(zone: string | null) {
    setSelectedBorder(null)
    setTable(null)
    patch({ zone: zone ?? undefined, vs: undefined }, false)
  }
  function selectBorder(border: BorderKey | null) {
    setSelectedBorder(border)
    setTable(null)
    if (border && selectedZone) patch({ zone: undefined, vs: undefined })
  }
  function toggleTable(t: SideTable) {
    setTable((cur) => (cur === t ? null : t))
    setSelectedBorder(null)
    if (selectedZone) patch({ zone: undefined, vs: undefined })
  }
  function setDate(d: string) {
    patch({ date: !d || d === maxDate ? undefined : d })
  }

  const metricItems = metric === 'price' ? scale.items : METRIC_CONFIG[metric].items
  const panelOpen = selectedZone !== null || selectedBorder !== null || table !== null

  return (
    <div className="h-full flex flex-col">
      {/* Controls */}
      <div className="border-b border-border bg-card px-3 py-2 flex sm:flex-wrap items-center gap-x-2 sm:gap-x-3 gap-y-2 text-xs">
        <select
          aria-label="Map metric"
          value={metric}
          onChange={(e) => setMetric(e.target.value as MapMetric)}
          className="xl:hidden max-sm:flex-1 max-sm:min-w-0 h-8 px-2 rounded border border-border bg-secondary text-foreground"
        >
          <optgroup label="Prices">
            {PRICE_METRICS.map((m) => <option key={m} value={m}>{METRIC_CONFIG[m].label}</option>)}
          </optgroup>
          <optgroup label="Generation">
            {GEN_METRICS.map((m) => <option key={m} value={m}>{METRIC_CONFIG[m].label}</option>)}
          </optgroup>
        </select>
        <div className="hidden xl:flex items-center gap-3">
          <Segments label="Prices" options={PRICE_METRICS.map((m) => [m, METRIC_CONFIG[m].label])} value={metric} onChange={setMetric} />
          <Segments label="Generation" options={GEN_METRICS.map((m) => [m, METRIC_CONFIG[m].label])} value={metric} onChange={setMetric} />
        </div>
        <Segments
          label="Borders"
          options={[['off', 'Off'], ['congestion', 'NTC'], ['spread', 'Price gap']]}
          value={lines ?? 'off'}
          onChange={(v) => setLines(v === 'off' ? null : v)}
        />
        <div className="ml-auto">
          <Segments
            label="Tables"
            options={[['zones', 'Zones'], ['borders', 'Borders']]}
            value={table}
            onChange={toggleTable}
          />
        </div>
      </div>

      {/* What the map says, in one line */}
      <div className="border-b border-border px-3 h-9 flex items-center gap-x-5 overflow-x-auto whitespace-nowrap text-xs">
        {powerLoading ? (
          <span className="text-muted-foreground">Loading...</span>
        ) : powerError ? (
          <span className="text-destructive">API unavailable</span>
        ) : (
          <>
            <span className="font-medium text-foreground">
              {METRIC_CONFIG[metric].heading}{when && `, ${when}`}
              {isGenMetric && isHistorical && hasDatePicker && <span className="text-amber-400"> (historical)</span>}
            </span>
            {metric === 'price' && medianPrice != null && <Fact label="Median zone" value={`${medianPrice.toFixed(0)} €/MWh`} />}
            {metric === 'price' && widest != null && (
              <button
                className="hover:opacity-80 transition-opacity"
                onClick={() => selectBorder({ from: widest.from, to: widest.to })}
                title={`${zoneName(widest.dear)} is ${widest.spread.toFixed(1)} €/MWh dearer than ${zoneName(widest.cheap)}, the widest gap among the ${borderRows.length} borders followed here. Click for the border.`}
              >
                <Fact label="Widest border gap" value={`${widest.dear} +${widest.spread.toFixed(0)} € over ${widest.cheap}`} color={priceDeltaColor(widest.spread)} />
              </button>
            )}
            {olderZones.length > 0 && (
              <span className="text-muted-foreground">* {olderZones.map(([z, d]) => `${zoneName(z)}: ${d}`).join(', ')}</span>
            )}
            {olderGen.length > 0 && (
              <span className="text-muted-foreground" title="The last day each of these zones has published in full.">
                Older: {olderGen.map(([z, d]) => `${zoneName(z)} ${shortDay(d, new Date())}`).join(', ')}
              </span>
            )}
            {(metric === 'renewable' || metric === 'dominant_fuel') && weightedRE != null && (
              <Fact label="Europe" value={`${weightedRE.toFixed(0)}% renewable`} />
            )}
            {metric === 'carbon_intensity' && weightedCI != null && <Fact label="Europe" value={`${weightedCI} gCO₂/kWh`} />}
            {metric === 'hydro_fill' && hydroData && (
              <>
                {['NO', 'SE', 'ES', 'FR'].map((cc) => {
                  const row = hydroData.countries.find((c) => c.country === cc)
                  if (!row || row.vs_avg5_pct == null) return null
                  const pct = row.vs_avg5_pct
                  const color = pct < -10 ? '#ef4444' : pct > 10 ? '#60a5fa' : '#9ca3af'
                  return (
                    <span key={cc} className="font-mono text-xs" style={{ color }}>
                      {cc}: {pct > 0 ? '+' : ''}{pct.toFixed(1)}%
                    </span>
                  )
                })}
                {(() => {
                  const total = hydroData.countries.reduce((s, c) => s + (c.stored_twh ?? 0), 0)
                  if (total === 0) return null
                  const wtd = hydroData.countries.reduce((s, c) => {
                    if (c.vs_avg5_pct == null || c.stored_twh == null) return s
                    return s + c.vs_avg5_pct * c.stored_twh
                  }, 0) / total
                  const color = wtd < -10 ? '#ef4444' : wtd > 10 ? '#60a5fa' : '#9ca3af'
                  return (
                    <span className="font-mono text-xs" style={{ color }}>
                      EU wtd: {wtd > 0 ? '+' : ''}{wtd.toFixed(1)}%
                    </span>
                  )
                })()}
              </>
            )}
            {hasDatePicker && (minDate || maxDate) && (
              <span className="flex items-center gap-1.5">
                <input
                  type="date"
                  aria-label="Generation day"
                  value={urlDate ?? genDate ?? ''}
                  min={minDate}
                  max={maxDate}
                  onChange={(e) => setDate(e.target.value)}
                  className="px-1.5 py-0.5 rounded border border-border bg-secondary text-foreground [color-scheme:dark]"
                />
                {isHistorical && (
                  <button onClick={() => setDate('')} className="px-2 py-0.5 rounded border border-border text-muted-foreground hover:text-foreground">
                    Latest
                  </button>
                )}
              </span>
            )}
            {nuclearCut && (
              <a href="/generation" className="text-amber-300 hover:opacity-80" title={nuclearCut.detail}>
                <span className="text-amber-400 font-medium">FR nuclear, heat</span> {nuclearCut.value}
              </a>
            )}
            {cfData && !isHistorical && <Conditions cf={cfData} />}
          </>
        )}
      </div>

      <div className="flex-1 min-h-0 flex">
        <div className="flex-1 min-w-0 flex flex-col">
          <div className="relative flex-1 min-h-0">
            <EuroMap
              powerByZone={powerByZone}
              genByZone={genByZone}
              hydroByZone={hydroByZone}
              selected={selectedZone}
              onSelect={selectZone}
              metric={metric}
              prices={prices}
            >
              {lines && (
                <InterconnectionLayer
                  congestion={congestionData?.rows ?? []}
                  flows={flowsData?.rows ?? []}
                  divergence={borderRows}
                  colorMode={lines}
                  selected={selectedBorder}
                  onSelect={selectBorder}
                />
              )}
            </EuroMap>
            <Legend
              title={lines === 'spread' ? 'Price gap' : lines ? 'NTC utilization' : METRIC_CONFIG[metric].title}
              items={lines === 'spread' ? DIVERGENCE_LEGEND : lines ? UTILIZATION_LEGEND : metricItems}
              noPrice={!lines && isPriceMetric(metric)}
            />
            <StaleBanner
              datasetKey="power"
              noteFor={(label) => (/hydro/i.test(label) ? metric === 'hydro_fill' : /generation/i.test(label) ? isGenMetric && metric !== 'hydro_fill' : isPriceMetric(metric))}
              className="max-sm:bottom-14 sm:bottom-8 sm:left-auto sm:right-3 sm:translate-x-0" />
          </div>
          {metric === 'price' && hourly && moment && (
            <TimeBar days={days} hours={hourly.hours} moment={moment} curve={curve} onChange={onMoment} />
          )}
        </div>

        {/* Beside the map from sm up, so it never covers the map's own controls */}
        {panelOpen && (
          <div className="fixed bottom-0 left-0 right-0 max-h-[75vh] bg-card border-t border-border z-[1000] overflow-y-auto rounded-t-xl sm:static sm:max-h-none sm:w-[26rem] sm:shrink-0 sm:border-t-0 sm:border-l sm:rounded-none">
            <div className="flex justify-center pt-2 pb-1 sm:hidden">
              <div className="w-8 h-1 rounded-full bg-border" />
            </div>
            {selectedZone && (
              <UnifiedZonePanel
                zone={selectedZone}
                powerLatest={powerByZone[selectedZone] ?? null}
                genItem={genByZone[selectedZone] ?? null}
                onClose={() => selectZone(null)}
                selectedDate={urlDate}
                allZones={powerData?.rows}
                compare={vs}
                onCompare={(z) => patch({ vs: z ?? undefined })}
                prices={metric === 'price' ? prices : null}
                day={prices?.older[selectedZone] ? powerByZone[selectedZone].price_date : moment?.day.day ?? null}
                hour={hourly && moment?.step != null ? deliveryTime(parseUtc(hourly.hours[moment.day.idx[moment.step]])).hour : null}
              />
            )}
            {selectedBorder && (() => {
              const bKey = [selectedBorder.from, selectedBorder.to].sort().join('|')
              const divRow = (divergenceData?.rows ?? []).find(
                (r) => [r.from_zone, r.to_zone].sort().join('|') === bKey,
              ) ?? null
              const divHist = (divergenceData?.history ?? []).find(
                (h) => [h.from_zone, h.to_zone].sort().join('|') === bKey,
              )?.history ?? []
              return (
                <BorderPanel
                  from={selectedBorder.from}
                  to={selectedBorder.to}
                  congestion={congestionData?.rows ?? []}
                  flows={flowsData?.rows ?? []}
                  divergenceRow={divRow}
                  divergenceHistory={divHist}
                  onClose={() => setSelectedBorder(null)}
                />
              )
            })()}
            {table === 'zones' && (
              <ZoneTable
                power={powerData?.rows ?? []}
                prices={prices?.values ?? {}}
                when={prices?.when ?? ''}
                gen={genData?.zones ?? []}
                onSelect={selectZone}
                onClose={() => setTable(null)}
              />
            )}
            {table === 'borders' && (
              <BordersTable
                divergence={borderRows}
                congestion={congestionData?.rows ?? []}
                when={prices?.when ?? ''}
                onSelect={(from, to) => selectBorder({ from, to })}
                onClose={() => setTable(null)}
              />
            )}
          </div>
        )}
      </div>
    </div>
  )
}

function Segments<T extends string>({ label, options, value, onChange }: {
  label: string
  options: [T, string][]
  value: string | null
  onChange: (v: T) => void
}) {
  return (
    <div role="group" aria-label={label} className="flex items-center gap-1.5">
      <span className="hidden sm:inline text-muted-foreground">{label}</span>
      <div className="flex rounded border border-border overflow-hidden">
        {options.map(([v, text]) => (
          <button
            key={v}
            onClick={() => onChange(v)}
            aria-pressed={v === value}
            className={`h-8 px-1.5 sm:px-2 whitespace-nowrap transition-colors ${
              v === value ? 'bg-primary text-primary-foreground' : 'text-muted-foreground hover:text-foreground hover:bg-secondary'
            }`}
          >
            {text}
          </button>
        ))}
      </div>
    </div>
  )
}

function Fact({ label, value, color }: { label: string; value: string; color?: string }) {
  return (
    <span>
      <span className="text-muted-foreground">{label} </span>
      <span className="font-medium text-foreground" style={{ color }}>{value}</span>
    </span>
  )
}

function Conditions({ cf }: { cf: EuCfLatestResponse }) {
  const month = cf.gen_date
    ? new Date(`${cf.gen_date}T12:00:00Z`).toLocaleDateString('en-GB', { month: 'long', timeZone: 'UTC' })
    : 'the month'
  const one = (name: string, v: number | null, avg: number | null, rank: number | null, installed: number | null, type: 'wind' | 'solar') => (
    <span title={`${name} ran at ${v ?? '--'}% of ${(installed ?? 0).toFixed(0)} GW installed. Average for ${month}: ${avg ?? '--'}%, percentile ${rank ?? '--'}.`}>
      <span className="text-muted-foreground">{name} </span>
      <span className="font-medium" style={{ color: cfRankColor(rank, type) }}>{v ?? '--'}%</span>
      {avg != null && <span className="text-muted-foreground"> (usually {avg}%)</span>}
    </span>
  )
  return (
    <span className="flex items-center gap-x-3 lg:ml-auto">
      <span className="text-muted-foreground">Capacity used{cf.gen_date ? `, ${shortDay(cf.gen_date, new Date())}` : ''}:</span>
      {one('Wind', cf.wind_cf, cf.wind_cf_month_avg, cf.wind_cf_month_pct_rank, cf.wind_installed_gw, 'wind')}
      {one('Solar', cf.solar_cf, cf.solar_cf_month_avg, cf.solar_cf_month_pct_rank, cf.solar_installed_gw, 'solar')}
    </span>
  )
}

/** Open from sm up; one tap away on a phone, where it would cover half the map. */
function Legend({ title, items, noPrice }: { title: string; items: { label: string; color: string }[]; noPrice: boolean }) {
  const [open, setOpen] = useState(() => window.matchMedia('(min-width: 640px)').matches)
  return (
    <div className="absolute bottom-3 left-3 z-[1000] bg-card/90 backdrop-blur border border-border rounded-lg text-xs">
      <button onClick={() => setOpen((v) => !v)} aria-expanded={open} className="w-full px-3 py-1.5 text-left font-medium text-muted-foreground hover:text-foreground">
        {title}
      </button>
      {open && (
        <div className="px-3 pb-2 space-y-1">
          {items.map(({ label, color }) => (
            <div key={label} className="flex items-center gap-1.5">
              <div className="w-3 h-2 rounded-sm flex-shrink-0" style={{ backgroundColor: color }} />
              <span className="text-muted-foreground">{label}</span>
            </div>
          ))}
          {/* Corsica has generation but no price, so under a price metric it needs a key
              entry of its own - otherwise its odd fill reads as an unexplained data gap. */}
          {noPrice && (
            <div className="flex items-center gap-1.5 pt-1 mt-1 border-t border-border">
              <div className="w-3 h-2 rounded-sm flex-shrink-0" style={{ backgroundColor: NO_PRICE_FILL, border: `1px dashed ${NO_PRICE_STROKE}` }} />
              <span className="text-muted-foreground">No market price</span>
            </div>
          )}
        </div>
      )}
    </div>
  )
}
