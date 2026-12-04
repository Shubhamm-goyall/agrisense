import { AnimatePresence, motion } from 'framer-motion'
import { AlertTriangle, Check } from 'lucide-react'
import { useLang } from '../lib/i18n.jsx'
import { SHC_TEXT } from '../lib/shc.js'

const STEPS = [
  { key: 'place', title: 'stPlace', detail: (d) => [d.village, d.district, d.state].filter(Boolean).join(', ') },
  { key: 'shc', title: 'stShc', detail: (d) => `${d.samples.toLocaleString('en-IN')} tests · ${d.level === 'nearby' ? `${d.n_villages} villages within ${d.label}` : d.label}` },
  { key: 'satellite', title: 'stSat', detail: (d) => d.available ? `Sentinel-2 · ${d.series.length} scenes · ${d.latest.date}` : d.reason },
  { key: 'soil', title: 'stSoil', detail: (d) => `${d.texture || 'Soil'} · pH ${d.properties.phh2o?.toFixed(1)}` },
  { key: 'power', title: 'stPower', detail: () => 'NASA POWER climatology' },
  { key: 'climate', title: 'stClimate', detail: (d) => `ERA5 ${d.years} · ${Math.round(d.annual_rain)} mm/yr` },
  { key: 'forecast', title: 'stForecast', detail: (d) => `${d.now.temp}°C · ${d.now.text}` },
  { key: 'outlook', title: 'stOutlook', detail: (d) => `ECMWF SEAS5 · ${d.months.length} months · ${d.months.map((m) => (m.temp_anom > 0 ? '+' : '') + m.temp_anom.toFixed(1) + '°').slice(0, 3).join(' ')}…` },
  { key: 'model', title: 'stModel', detail: (d) => `${d.ranked.length} crops · ${d.model.districts} districts learned` },
]

export default function AnalysisFeed({ events, error, area, onCancel }) {
  const { t, lang } = useLang()
  const done = STEPS.filter((s) => events[s.key]?.status === 'done').length
  return (
    <motion.aside
      initial={{ opacity: 0, x: -30, filter: 'blur(10px)' }}
      animate={{ opacity: 1, x: 0, filter: 'blur(0px)', transition: { duration: 0.7 } }}
      exit={{ opacity: 0, x: -20, filter: 'blur(8px)', transition: { duration: 0.4 } }}
      className="absolute bottom-3 left-3 right-3 z-20 rounded-3xl glass p-6 md:bottom-auto md:right-auto md:top-24 md:w-[410px]"
    >
      <div className="kicker flex items-center justify-between">
        <span className="flex items-center gap-2"><span className="relative flex h-2 w-2"><i className="pulse-ring absolute inset-0 rounded-full bg-leaf" /><i className="relative h-2 w-2 rounded-full bg-leaf" /></span> Live</span>
        <span className="num text-bone/60">{done}/{STEPS.length}</span>
      </div>
      <h2 className="mt-3 text-[28px] font-semibold leading-tight tracking-tight">{t('checking')}</h2>
      {area && <div className="num mt-1 text-[12px] text-bone/45">{area.acre.toFixed(2)} {t('acres')}</div>}
      <div className="mt-4 h-[3px] overflow-hidden rounded-full bg-white/10">
        <motion.div className="h-full rounded-full bg-leaf shadow-[0_0_12px_#c8f169]" animate={{ width: `${(done / STEPS.length) * 100}%` }} transition={{ duration: 0.6 }} />
      </div>
      <ol className="mt-5 space-y-1">
        {STEPS.map((s, i) => {
          const ev = events[s.key]
          const status = ev?.status || (i === 0 || events.place ? 'running' : 'waiting')
          return (
            <li key={s.key} className="flex items-start gap-3 rounded-xl px-2 py-2">
              <div className="mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center">
                {status === 'done' && <motion.span initial={{ scale: 0 }} animate={{ scale: 1 }} className="flex h-5 w-5 items-center justify-center rounded-full bg-leaf text-ink-950"><Check size={12} strokeWidth={3} /></motion.span>}
                {status === 'error' && <AlertTriangle size={16} className="text-ember" />}
                {status === 'running' && <span className="h-4 w-4 animate-spin rounded-full border-2 border-leaf/25 border-t-leaf" />}
                {status === 'waiting' && <span className="h-1.5 w-1.5 rounded-full bg-white/20" />}
              </div>
              <div className="min-w-0 flex-1">
                <div className={`flex items-center justify-between text-[14px] ${status === 'waiting' ? 'text-bone/35' : 'text-bone'}`}>
                  <span>{s.title === 'stShc' ? (SHC_TEXT.step[lang] || SHC_TEXT.step.en) : t(s.title)}</span>
                  {ev?.ms != null && status === 'done' && <span className="num text-[10.5px] text-bone/40">{(ev.ms / 1000).toFixed(1)}s</span>}
                </div>
                <AnimatePresence>
                  {status === 'done' && ev.data && (
                    <motion.div initial={{ opacity: 0, height: 0 }} animate={{ opacity: 1, height: 'auto' }} className="num truncate text-[11px] text-leaf/80">{s.detail(ev.data)}</motion.div>
                  )}
                  {status === 'error' && <div className="text-[11px] text-ember/80">{ev.data?.message || 'Unavailable — continuing without it'}</div>}
                  {status === 'running' && <div className="shimmer mt-1.5 h-[6px] w-2/3 rounded-full" />}
                </AnimatePresence>
              </div>
            </li>
          )
        })}
      </ol>
      {error && <div className="mt-3 rounded-xl border border-ember/30 bg-ember/10 p-3 text-[12.5px] text-ember">{error}</div>}
      <button onClick={onCancel} className="mt-4 w-full text-center text-[12.5px] text-bone/40 hover:text-bone/80">{t('cancel')}</button>
    </motion.aside>
  )
}
