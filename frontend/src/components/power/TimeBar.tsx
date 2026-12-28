import { ChevronLeft, ChevronRight, Pause, Play } from 'lucide-react'
import { useEffect, useState, type CSSProperties } from 'react'
import { clockLabel, dayLabel, parseUtc } from '@/lib/deliveryTime'
import type { Moment, PriceDay } from '@/lib/priceView'
import { cn } from '@/lib/utils'

const STEP_MS = 800
const BTN = 'flex items-center justify-center h-8 min-w-8 rounded border border-border text-muted-foreground hover:text-foreground hover:bg-secondary disabled:opacity-30 disabled:hover:bg-transparent transition-colors'

interface Props {
  days: PriceDay[]
  hours: string[]
  moment: Moment
  /** Median zone price at each hour of the day: the shape behind the slider. */
  curve: (number | null)[]
  onChange: (m: Moment) => void
}

/** Picks the hour the price map shows: play, drag, or arrow keys on the slider. */
export function TimeBar({ days, hours, moment, curve, onChange }: Props) {
  const [playing, setPlaying] = useState(false)
  const { day, step } = moment
  const last = day.idx.length - 1
  const dayPos = days.findIndex((d) => d.day === day.day)

  useEffect(() => {
    if (!playing) return
    const id = setTimeout(() => {
      const next = step == null ? 0 : step + 1
      onChange({ day, step: next })
      if (next >= last) setPlaying(false)
    }, STEP_MS)
    return () => clearTimeout(id)
  }, [playing, step, day, last, onChange])

  const toggle = () => {
    if (!playing && step === last) onChange({ day, step: 0 })
    setPlaying((p) => !p)
  }
  const goDay = (by: number) => {
    setPlaying(false)
    const next = days[dayPos + by]
    onChange({ day: next, step: step == null ? null : Math.min(step, next.idx.length - 1) })
  }

  const from = (i: number) => parseUtc(hours[day.idx[i]])
  const span = step == null ? 'day average' : `${clockLabel(from(step))}-${clockLabel(from(step) + 3600e3)}`

  const known = curve.filter((v): v is number => v != null)
  const lo = Math.min(0, ...known)
  const hi = Math.max(...known, lo + 1)
  const y = (v: number) => 34 - ((v - lo) / (hi - lo)) * 32
  const steps = curve.map((v, i) => (v == null ? '' : `M${i} 36V${y(v)}H${i + 1}V36Z`)).join('')

  return (
    <div className="border-t border-border bg-card px-3 py-2 flex flex-wrap items-center gap-x-2 sm:gap-x-3 gap-y-2 text-xs">
      <button onClick={toggle} className={BTN} aria-label={playing ? 'Pause' : 'Play the day hour by hour'}>
        {playing ? <Pause className="w-3.5 h-3.5" /> : <Play className="w-3.5 h-3.5" />}
      </button>
      <div className="flex items-center gap-1">
        <button onClick={() => goDay(-1)} disabled={dayPos <= 0} className={BTN} aria-label="Previous day">
          <ChevronLeft className="w-3.5 h-3.5" />
        </button>
        <span className="w-20 text-center text-foreground">{dayLabel(day.day)}</span>
        <button onClick={() => goDay(1)} disabled={dayPos >= days.length - 1} className={BTN} aria-label="Next day">
          <ChevronRight className="w-3.5 h-3.5" />
        </button>
      </div>
      <button
        onClick={() => { setPlaying(false); onChange({ day, step: null }) }}
        aria-pressed={step == null}
        className={cn(BTN, 'px-2.5', step == null && 'bg-primary text-primary-foreground hover:bg-primary hover:text-primary-foreground')}
      >
        <span className="max-sm:sr-only">Day&nbsp;</span><span className="max-sm:first-letter:uppercase inline-block">average</span>
      </button>
      <span className="ml-auto sm:ml-0 sm:order-last sm:w-24 text-right tabular-nums text-foreground" aria-live={playing ? 'off' : 'polite'}>
        <span className={step == null ? 'max-sm:hidden' : undefined}>{span}</span>
      </span>
      <div className="basis-full sm:basis-0 sm:flex-1 min-w-0">
        <div className="relative h-9">
          <svg viewBox={`0 0 ${day.idx.length} 36`} preserveAspectRatio="none" className="absolute inset-0 w-full h-full" aria-hidden>
            <path d={steps} className="fill-muted-foreground/35" />
            {step != null && curve[step] != null && (
              <path d={`M${step} 36V${y(curve[step] as number)}H${step + 1}V36Z`} className="fill-primary" />
            )}
          </svg>
          <input
            type="range"
            min={0}
            max={last}
            step={1}
            value={step ?? 0}
            onChange={(e) => { setPlaying(false); onChange({ day, step: Number(e.target.value) }) }}
            aria-label="Delivery hour (CET)"
            aria-valuetext={`${dayLabel(day.day)}, ${span}`}
            style={{ '--hours': day.idx.length } as CSSProperties}
            className={`hour-slider absolute inset-0 w-full ${step == null ? 'is-average' : ''}`}
          />
        </div>
        <div className="flex justify-between text-[10px] text-muted-foreground leading-none pt-1" aria-hidden>
          {[0, 6, 12, 18].map((h) => <span key={h}>{String(h).padStart(2, '0')}:00</span>)}
          <span>24:00 CET</span>
        </div>
      </div>
    </div>
  )
}
