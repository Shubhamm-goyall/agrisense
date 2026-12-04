import { motion } from 'framer-motion'
import { MONTHS } from '../lib/agro.js'

export function Ring({ value, size = 132, stroke = 9, color = '#c8f169', children }) {
  const r = (size - stroke) / 2
  const c = 2 * Math.PI * r
  return (
    <div className="relative" style={{ width: size, height: size }}>
      <svg width={size} height={size} className="-rotate-90">
        <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke="rgba(255,255,255,.08)" strokeWidth={stroke} />
        <motion.circle
          cx={size / 2} cy={size / 2} r={r} fill="none" stroke={color} strokeWidth={stroke} strokeLinecap="round"
          strokeDasharray={c} initial={{ strokeDashoffset: c }} animate={{ strokeDashoffset: c * (1 - value) }}
          transition={{ duration: 1.4, ease: [0.2, 0.7, 0.2, 1] }} style={{ filter: `drop-shadow(0 0 8px ${color}88)` }}
        />
      </svg>
      <div className="absolute inset-0 flex flex-col items-center justify-center">{children}</div>
    </div>
  )
}

/** NDVI time series */
export function NdviSpark({ series, height = 92 }) {
  const w = 360
  const pad = { l: 4, r: 4, t: 14, b: 20 }
  const xs = series.map((_, i) => pad.l + (i / Math.max(1, series.length - 1)) * (w - pad.l - pad.r))
  const y = (v) => pad.t + (1 - Math.max(0, Math.min(1, v / 0.9))) * (height - pad.t - pad.b)
  const d = series.map((s, i) => `${i ? 'L' : 'M'}${xs[i]},${y(s.ndvi)}`).join(' ')
  const area = `${d} L${xs.at(-1)},${height - pad.b} L${xs[0]},${height - pad.b} Z`
  return (
    <svg viewBox={`0 0 ${w} ${height}`} className="w-full overflow-visible">
      <defs>
        <linearGradient id="ndviFill" x1="0" x2="0" y1="0" y2="1">
          <stop offset="0" stopColor="#c8f169" stopOpacity=".35" /><stop offset="1" stopColor="#c8f169" stopOpacity="0" />
        </linearGradient>
      </defs>
      {[0.2, 0.4, 0.6].map((g) => (
        <g key={g}>
          <line x1={0} x2={w} y1={y(g)} y2={y(g)} stroke="rgba(255,255,255,.06)" strokeDasharray="3 4" />
          <text x={w} y={y(g) - 3} textAnchor="end" className="num fill-bone/25 text-[9px]">{g.toFixed(1)}</text>
        </g>
      ))}
      <motion.path d={area} fill="url(#ndviFill)" initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ delay: 0.6, duration: 0.8 }} />
      <motion.path d={d} fill="none" stroke="#c8f169" strokeWidth="2" initial={{ pathLength: 0 }} animate={{ pathLength: 1 }} transition={{ duration: 1.4, ease: 'easeInOut' }} />
      {series.map((s, i) => (
        <g key={s.date}>
          <motion.circle cx={xs[i]} cy={y(s.ndvi)} r={i === series.length - 1 ? 4.5 : 3} fill={i === series.length - 1 ? '#c8f169' : '#07100b'} stroke="#c8f169" strokeWidth="1.5"
            initial={{ scale: 0 }} animate={{ scale: 1 }} transition={{ delay: 0.3 + i * 0.12 }} />
          <text x={xs[i]} y={height - 4} textAnchor={i === 0 ? 'start' : i === series.length - 1 ? 'end' : 'middle'} className="num fill-bone/40 text-[9px]">
            {new Date(s.date).toLocaleDateString('en-GB', { day: 'numeric', month: 'short' })}
          </text>
        </g>
      ))}
    </svg>
  )
}

/** 12-month climate normals: rainfall bars + temperature line, season months highlighted */
export function ClimateChart({ months, highlight = [], height = 150 }) {
  const w = 380
  const pad = { l: 6, r: 6, t: 18, b: 20 }
  const bw = (w - pad.l - pad.r) / 12
  const maxRain = Math.max(60, ...months.map((m) => m.rain))
  const temps = months.map((m) => m.temp)
  const tMin = Math.min(...temps) - 3, tMax = Math.max(...temps) + 3
  const ty = (t) => pad.t + (1 - (t - tMin) / (tMax - tMin)) * (height - pad.t - pad.b)
  const ry = (r) => (r / maxRain) * (height - pad.t - pad.b)
  const line = months.map((m, i) => `${i ? 'L' : 'M'}${pad.l + bw * i + bw / 2},${ty(m.temp)}`).join(' ')
  return (
    <svg viewBox={`0 0 ${w} ${height}`} className="w-full overflow-visible">
      {months.map((m, i) => {
        const on = highlight.includes(i + 1)
        const h = ry(m.rain)
        return (
          <g key={i}>
            {on && <rect x={pad.l + bw * i} y={pad.t - 10} width={bw} height={height - pad.t - pad.b + 10} fill="rgba(200,241,105,.06)" />}
            <motion.rect
              x={pad.l + bw * i + bw * 0.22} width={bw * 0.56} rx={2}
              initial={{ height: 0, y: height - pad.b }} animate={{ height: h, y: height - pad.b - h }}
              transition={{ delay: i * 0.04, duration: 0.7, ease: [0.2, 0.7, 0.2, 1] }}
              fill={on ? '#7dd3fc' : 'rgba(125,211,252,.28)'}
            />
            <text x={pad.l + bw * i + bw / 2} y={height - 5} textAnchor="middle" className={`num text-[9.5px] ${on ? 'fill-leaf' : 'fill-bone/35'}`}>{MONTHS[i]}</text>
          </g>
        )
      })}
      <motion.path d={line} fill="none" stroke="#f3c969" strokeWidth="2" initial={{ pathLength: 0 }} animate={{ pathLength: 1 }} transition={{ delay: 0.4, duration: 1.2 }} />
      {months.map((m, i) => (
        <circle key={i} cx={pad.l + bw * i + bw / 2} cy={ty(m.temp)} r={2.2} fill="#f3c969" />
      ))}
    </svg>
  )
}

/** Diverging bars: how each input pushes the crop's probability */
export function DriverBars({ drivers }) {
  const max = Math.max(0.01, ...drivers.map((d) => Math.abs(d.impact)))
  return (
    <div className="space-y-2">
      {drivers.map((d, i) => {
        const w = (Math.abs(d.impact) / max) * 50
        const pos = d.impact >= 0
        return (
          <div key={d.feature} className="grid grid-cols-[110px_1fr_48px] items-center gap-3 text-[12px]">
            <span className="truncate text-bone/65">{d.label}</span>
            <div className="relative h-[18px]">
              <div className="absolute inset-y-0 left-1/2 w-px bg-white/15" />
              <motion.div
                className={`absolute top-[3px] h-3 rounded-sm ${pos ? 'bg-leaf' : 'bg-ember'}`}
                style={pos ? { left: '50%' } : { right: '50%' }}
                initial={{ width: 0 }} animate={{ width: `${w}%` }} transition={{ delay: 0.1 + i * 0.06, duration: 0.7 }}
              />
            </div>
            <span className={`num text-right text-[11px] ${Math.round(Math.abs(d.impact * 100)) === 0 ? 'text-bone/35' : pos ? 'text-leaf' : 'text-ember'}`}>{Math.round(Math.abs(d.impact * 100)) === 0 ? '0' : `${pos ? '+' : '−'}${Math.round(Math.abs(d.impact * 100))}`}</span>
          </div>
        )
      })}
    </div>
  )
}

/** Where the field's value sits relative to the crop's ideal band */
export function RangeBar({ value, low, high, min, max, status }) {
  const pos = (v) => `${Math.max(0, Math.min(100, ((v - min) / (max - min)) * 100))}%`
  const color = status === 'ideal' ? '#c8f169' : status === 'ok' ? '#f3c969' : '#ff7a59'
  return (
    <div className="relative h-2 rounded-full bg-white/[0.07]">
      <motion.div className="absolute inset-y-0 rounded-full bg-leaf/25" initial={{ opacity: 0 }} animate={{ opacity: 1 }}
        style={{ left: pos(low), width: `calc(${pos(high)} - ${pos(low)})` }} />
      <motion.div className="absolute top-1/2 h-3.5 w-3.5 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-ink-950"
        style={{ background: color, boxShadow: `0 0 10px ${color}` }} initial={{ left: '0%' }} animate={{ left: pos(value) }} transition={{ duration: 0.9, ease: [0.2, 0.7, 0.2, 1] }} />
    </div>
  )
}
