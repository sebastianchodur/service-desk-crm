import { useState } from 'react'

export const INK = '#161616'
export const ACCENT = '#1d4e89'
export const GREY = '#b9b9b4'

type Series = { key: string; label: string; color: string }

/** Grouped vertical bars over a day axis, with a hover readout. */
export function DayBars({ data, series, height = 200 }: { data: Record<string, number | string>[]; series: Series[]; height?: number }) {
  const [hover, setHover] = useState<number | null>(null)
  const w = 720
  const pad = { l: 32, r: 8, t: 10, b: 24 }
  const max = Math.max(1, ...data.flatMap((d) => series.map((s) => Number(d[s.key]))))
  const nice = Math.ceil(max / 5) * 5
  const iw = w - pad.l - pad.r
  const ih = height - pad.t - pad.b
  const slot = iw / data.length
  const bw = Math.max(1.5, (slot * 0.75) / series.length)
  const y = (v: number) => pad.t + ih - (v / nice) * ih
  const ticks = [0, nice / 2, nice]
  const every = Math.ceil(data.length / 10)
  const h = hover !== null ? data[hover] : null
  return (
    <div>
      <div className="mb-2 flex flex-wrap gap-4 text-[13px] text-muted">
        {series.map((s) => (
          <span key={s.key} className="inline-flex items-center gap-1.5">
            <span className="inline-block h-2.5 w-2.5" style={{ background: s.color }} />
            {s.label}
            {h && <b className="num text-ink">{String(h[s.key])}</b>}
          </span>
        ))}
        {h && <span className="num">{String(h.day).split('-').reverse().slice(0, 2).join('. ')}.</span>}
      </div>
      <svg viewBox={`0 0 ${w} ${height}`} className="w-full" role="img" aria-label="Graf po dňoch" onMouseLeave={() => setHover(null)}>
        {ticks.map((t) => (
          <g key={t}>
            <line x1={pad.l} x2={w - pad.r} y1={y(t)} y2={y(t)} stroke="#ecece8" />
            <text x={pad.l - 6} y={y(t) + 4} textAnchor="end" fontSize="11" fill="#6b6b68">
              {t}
            </text>
          </g>
        ))}
        {data.map((d, i) => (
          <g key={i} onMouseEnter={() => setHover(i)}>
            <rect x={pad.l + i * slot} y={pad.t} width={slot} height={ih} fill={hover === i ? '#f3f3f0' : 'transparent'} />
            {series.map((s, j) => {
              const v = Number(d[s.key])
              return (
                <rect
                  key={s.key}
                  x={pad.l + i * slot + slot * 0.125 + j * bw}
                  y={y(v)}
                  width={bw - 0.5}
                  height={pad.t + ih - y(v)}
                  fill={s.color}
                />
              )
            })}
            {i % every === 0 && (
              <text x={pad.l + i * slot + slot / 2} y={height - 6} textAnchor="middle" fontSize="11" fill="#6b6b68">
                {String(d.day).slice(8, 10)}.{String(d.day).slice(5, 7)}.
              </text>
            )}
          </g>
        ))}
      </svg>
    </div>
  )
}

/** Horizontal bars with the value written at the end. */
export function HBars({ rows, color = INK, format = (v: number) => String(v) }: { rows: [string, number][]; color?: string; format?: (v: number) => string }) {
  const max = Math.max(1, ...rows.map((r) => r[1]))
  return (
    <div className="flex flex-col gap-1.5">
      {rows.map(([label, v]) => (
        <div key={label} className="grid grid-cols-[minmax(90px,38%)_1fr] items-center gap-3 text-[13px]">
          <span className="truncate text-muted" title={label}>
            {label}
          </span>
          <div className="flex items-center gap-2">
            <div className="h-3.5" style={{ width: `${(v / max) * 100}%`, minWidth: v ? 2 : 0, background: color }} />
            <span className="num shrink-0">{format(v)}</span>
          </div>
        </div>
      ))}
    </div>
  )
}

/** One bar split into parts that add up to a whole, with a legend underneath. */
export function SplitBar({ parts }: { parts: { label: string; value: number; color: string }[] }) {
  const total = parts.reduce((a, p) => a + p.value, 0) || 1
  return (
    <div>
      <div className="flex h-3.5 w-full overflow-hidden bg-field">
        {parts.map((p) => (
          <div key={p.label} style={{ width: `${(p.value / total) * 100}%`, background: p.color }} title={`${p.label} ${p.value}`} />
        ))}
      </div>
      <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-[13px] text-muted">
        {parts.map((p) => (
          <span key={p.label} className="inline-flex items-center gap-1.5">
            <span className="inline-block h-2.5 w-2.5" style={{ background: p.color }} />
            {p.label} <b className="num text-ink">{p.value}</b>
          </span>
        ))}
      </div>
    </div>
  )
}
