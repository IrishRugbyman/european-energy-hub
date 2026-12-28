import { useQuery } from '@tanstack/react-query'
import { useMemo } from 'react'
import { Area, CartesianGrid, ComposedChart, Line, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { api, type HourlyProfilePoint } from '@/lib/api'
import { dayCurve, forecastRange } from '@/lib/dayCurve'
import { buildPriceHeatmap, dayLabel, type HourlyPrice } from '@/lib/deliveryTime'
import { ALL_ZONES, hasNoPrice, zoneName } from '@/lib/scales'

// Checked for colour-blind separation and contrast on the card surface.
const MAIN = '#3187d8'
const OTHER = '#c98500'
const BEFORE = '#8b93a1'
const USUAL = '#5b6472'
/** The only zone the forecast desk forecasts. */
const FORECAST_ZONE = 'DE-LU'

const hh = (h: number) => `${String(h).padStart(2, '0')}:00`

interface Series {
  key: 'price' | 'before' | 'usual' | 'other'
  name: string
  color: string
  width: number
  dash?: string
}

interface Props {
  zone: string
  compare: string | null
  onCompare: (zone: string | null) => void
  hourly: HourlyPrice[] | undefined
  profile: HourlyProfilePoint[] | undefined
  loading: boolean
  /** Delivery day to draw; null for the latest. */
  day: string | null
  /** Clock hour on the map, marked on the chart. */
  hour: number | null
}

export function PriceDayChart({ zone, compare, onCompare, hourly, profile, loading, day, hour }: Props) {
  const { data: otherData } = useQuery({
    queryKey: ['power-zone', compare],
    queryFn: () => api.powerZone(compare!),
    enabled: compare != null && !hasNoPrice(compare),
  })
  const { data: forecast } = useQuery({
    queryKey: ['track-record', 'latest'],
    queryFn: api.trackRecordLatest,
    staleTime: 15 * 60 * 1000,
    enabled: zone === FORECAST_ZONE && !compare,
  })

  const rows = useMemo(() => buildPriceHeatmap(hourly ?? [], 9), [hourly])
  const otherRows = useMemo(() => buildPriceHeatmap(otherData?.hourly_recent ?? [], 9), [otherData])
  const shown = day ?? rows[0]?.day ?? null
  const range = useMemo(
    () => (shown && zone === FORECAST_ZONE && !compare ? forecastRange(forecast, shown) : new Map<number, [number, number]>()),
    [forecast, shown, zone, compare],
  )
  const data = useMemo(
    () => (shown ? dayCurve(shown, rows, profile ?? [], otherRows, range) : []),
    [shown, rows, profile, otherRows, range],
  )
  const has = (k: Series['key']) => data.some((p) => p[k] != null)

  const lines: Series[] = compare
    ? [
        { key: 'price', name: zoneName(zone), color: MAIN, width: 2 },
        { key: 'other', name: zoneName(compare), color: OTHER, width: 2 },
      ]
    : [
        { key: 'usual', name: '90-day average', color: USUAL, width: 1.5, dash: '4 3' },
        { key: 'before', name: 'Day before', color: BEFORE, width: 1.5 },
        { key: 'price', name: shown ? dayLabel(shown) : 'Price', color: MAIN, width: 2 },
      ]
  const visible = lines.filter((l) => has(l.key))

  return (
    <>
      <div className="flex items-center justify-between gap-2 mb-2 text-xs">
        <p className="text-muted-foreground">Price by hour{shown && `, ${dayLabel(shown)}`} (€/MWh, CET)</p>
        <select
          aria-label="Compare with another zone"
          value={compare ?? ''}
          onChange={(e) => onCompare(e.target.value || null)}
          className="h-7 max-w-36 px-1.5 rounded border border-border bg-secondary text-foreground"
        >
          <option value="">Compare with...</option>
          {ALL_ZONES.filter((z) => z !== zone && !hasNoPrice(z))
            .sort((a, b) => zoneName(a).localeCompare(zoneName(b)))
            .map((z) => <option key={z} value={z}>{zoneName(z)}</option>)}
        </select>
      </div>
      {!has('price') && !has('other') ? (
        <div className="flex items-center justify-center h-44 text-xs text-muted-foreground">
          {loading ? 'Loading...' : `No hourly price${shown ? ` for ${dayLabel(shown)}` : ''}`}
        </div>
      ) : (
        <ResponsiveContainer width="100%" height={176}>
          <ComposedChart data={data} margin={{ top: 4, right: 8, bottom: 0, left: 0 }}>
            <CartesianGrid stroke="#1e293b" vertical={false} />
            <XAxis dataKey="hour" ticks={[0, 6, 12, 18, 23]} tickFormatter={hh} tick={{ fontSize: 10, fill: '#94a3b8' }} tickLine={false} />
            <YAxis tick={{ fontSize: 10, fill: '#94a3b8' }} tickLine={false} axisLine={false} width={34} />
            <ReferenceLine y={0} stroke="#475569" />
            {hour != null && <ReferenceLine x={hour} stroke="#e2e8f0" strokeOpacity={0.6} />}
            <Tooltip
              contentStyle={{ background: '#0f1117', border: '1px solid #1e293b', fontSize: 11 }}
              itemStyle={{ color: '#e2e8f0' }}
              labelFormatter={(h) => `${hh(Number(h))}-${hh(Number(h) + 1)}`}
              formatter={(v, name) => [
                Array.isArray(v) ? `${Number(v[0]).toFixed(0)} to ${Number(v[1]).toFixed(0)}` : typeof v === 'number' ? v.toFixed(1) : '--',
                String(name),
              ]}
            />
            {range.size > 0 && (
              <Area dataKey="range" name="Our forecast, 80% range" stroke="none" fill={MAIN} fillOpacity={0.18} isAnimationActive={false} />
            )}
            {visible.map((l) => (
              <Line key={l.key} dataKey={l.key} name={l.name} stroke={l.color} strokeWidth={l.width} strokeDasharray={l.dash} dot={false} isAnimationActive={false} />
            ))}
          </ComposedChart>
        </ResponsiveContainer>
      )}
      <div className="flex flex-wrap gap-x-4 gap-y-1 mt-1 text-xs text-muted-foreground">
        {[...visible].reverse().map((l) => (
          <span key={l.key} className="flex items-center gap-1.5">
            <span className="w-4 border-t-2" style={{ borderColor: l.color, borderStyle: l.dash ? 'dashed' : 'solid' }} />
            {l.name}
          </span>
        ))}
        {range.size > 0 && (
          <span className="flex items-center gap-1.5" title="The forecast desk's headline model, issued before the auction. Its record is on the Track record page.">
            <span className="w-4 h-2.5 rounded-sm" style={{ backgroundColor: MAIN, opacity: 0.3 }} />
            Our forecast before the auction (80% range)
          </span>
        )}
      </div>
    </>
  )
}
