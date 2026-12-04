import { motion } from 'framer-motion'
import { Check, Droplets, CalendarRange, Pencil, HelpCircle, Volume2, Loader2, LocateFixed, MapPin, MousePointerClick, Pentagon, Radar, Search, Sparkles, Undo2, X } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { searchPlaces } from '../lib/api.js'
import { SEASONS } from '../lib/agro.js'
import { speak, useLang } from '../lib/i18n.jsx'

export function Segmented({ value, options, onChange, size = 'md' }) {
  const id = options.map((x) => x.value).join()
  return (
    <div className="relative flex rounded-xl border border-white/10 bg-white/[0.03] p-1">
      {options.map((o) => (
        <button
          key={o.value}
          onClick={() => onChange(o.value)}
          className={`relative z-10 min-w-0 flex-1 rounded-lg px-1.5 sm:px-2 ${size === 'sm' ? 'py-2 text-[12.5px] sm:py-1.5' : 'py-2.5 text-[14px]'} leading-tight transition-colors ${value === o.value ? 'text-ink-950' : 'text-bone/65 hover:text-bone'}`}
        >
          {value === o.value && <motion.span layoutId={`seg-${id}`} className="absolute inset-0 -z-10 rounded-lg bg-leaf" transition={{ type: 'spring', stiffness: 500, damping: 38 }} />}
          <span className="font-medium">{o.label}</span>
          {o.sub && <span className={`block text-[10.5px] ${value === o.value ? 'text-ink-950/60' : 'text-bone/35'}`}>{o.sub}</span>}
        </button>
      ))}
    </div>
  )
}

function PlaceSearch({ onPlace }) {
  const { t } = useLang()
  const [q, setQ] = useState('')
  const [res, setRes] = useState([])
  const [busy, setBusy] = useState(false)
  const timer = useRef()
  useEffect(() => {
    clearTimeout(timer.current)
    if (q.trim().length < 3) { setRes([]); return }
    timer.current = setTimeout(async () => {
      setBusy(true)
      try { setRes(await searchPlaces(q)) } finally { setBusy(false) }
    }, 380)
  }, [q])
  return (
    <div className="relative">
      <div className="flex items-center gap-2 rounded-xl border border-white/10 bg-white/[0.04] px-3 focus-within:border-leaf/50">
        {busy ? <Loader2 size={16} className="animate-spin text-leaf" /> : <Search size={16} className="text-bone/45" />}
        <input value={q} onChange={(e) => setQ(e.target.value)} placeholder={t('search')}
          className="w-full bg-transparent py-3 text-[14.5px] outline-none placeholder:text-bone/35" />
        {q && <button onClick={() => setQ('')} aria-label="clear"><X size={15} className="text-bone/40" /></button>}
      </div>
      {res.length > 0 && (
        <div className="absolute inset-x-0 top-full z-10 mt-2 overflow-hidden rounded-xl glass">
          {res.map((p) => (
            <button key={p.name} onClick={() => { onPlace(p); setRes([]); setQ(p.name.split(',')[0]) }}
              className="flex w-full items-start gap-2 px-3 py-3 text-left text-[13px] text-bone/75 hover:bg-white/5">
              <MapPin size={14} className="mt-0.5 shrink-0 text-leaf" /><span className="line-clamp-2">{p.name}</span>
            </button>
          ))}
        </div>
      )}
    </div>
  )
}

/** First-visit guide: three picture steps a farmer can also listen to. */
function Guide({ onClose }) {
  const { t, lang } = useLang()
  const steps = [[Search, 'g1'], [Pentagon, 'g2'], [Radar, 'g3']]
  return (
    <motion.div initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} className="mt-4 rounded-2xl border border-leaf/25 bg-leaf/[0.05] p-4">
      <div className="mb-3 flex items-center justify-between">
        <span className="kicker text-leaf">{t('howTo')}</span>
        <button onClick={() => speak(steps.map(([, k], i) => `${i + 1}. ${t(k)}`).join(' '), lang)} className="chip border-leaf/30 text-leaf"><Volume2 size={12} /> {t('listen')}</button>
      </div>
      <ol className="space-y-3">
        {steps.map(([Icon, k], i) => (
          <li key={k} className="flex items-start gap-3">
            <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-leaf text-[16px] font-semibold text-ink-950">{i + 1}</span>
            <div className="flex-1 pt-0.5 text-[15px] leading-snug text-bone/90"><Icon size={15} className="mr-1.5 inline text-leaf" />{t(k)}</div>
          </li>
        ))}
      </ol>
      <button onClick={onClose} className="btn-primary mt-4 w-full justify-center py-3 text-[15px]">{t('gotIt')}</button>
    </motion.div>
  )
}

export default function Toolbar(p) {
  const { t } = useLang()
  const [guide, setGuide] = useState(() => !localStorage.getItem('agrisense.guided'))
  const closeGuide = () => { localStorage.setItem('agrisense.guided', '1'); setGuide(false); window.speechSynthesis?.cancel() }
  const { phase, vertices, closed, area } = p
  const drawing = phase === 'draw' && !closed
  const [locating, setLocating] = useState(false)
  const [editing, setEditing] = useState(false)
  useEffect(() => { if (!closed) setEditing(false) }, [closed])
  const auto = p.auto
  const showAuto = closed && auto && !auto.loading && !editing

  const locate = () => {
    if (!navigator.geolocation || !window.isSecureContext) { p.onNotice('locUnavailable'); return }
    setLocating(true)
    const found = (pos) => { setLocating(false); p.onPlace({ lat: pos.coords.latitude, lon: pos.coords.longitude, mine: true }) }
    const failed = (err) => { setLocating(false); p.onNotice(err.code === 1 ? 'locDenied' : 'locFailed') }
    // GPS first; laptops have no GPS and can time out, so try once more with Wi-Fi positioning
    navigator.geolocation.getCurrentPosition(found,
      (err) => err.code === 1 ? failed(err)
        : navigator.geolocation.getCurrentPosition(found, failed, { enableHighAccuracy: false, timeout: 20000, maximumAge: 600000 }),
      { enableHighAccuracy: true, timeout: 12000, maximumAge: 60000 })
  }

  return (
    <motion.aside
      initial={{ opacity: 0, x: -30, filter: 'blur(10px)' }}
      animate={{ opacity: 1, x: 0, filter: 'blur(0px)', transition: { delay: 0.5, duration: 0.8, ease: [0.2, 0.7, 0.2, 1] } }}
      exit={{ opacity: 0, x: -20, transition: { duration: 0.35 } }}
      className="scroll-slim absolute bottom-3 left-3 right-3 z-20 max-h-[62vh] overflow-y-auto rounded-3xl glass p-5 md:bottom-auto md:right-auto md:top-24 md:max-h-[calc(100vh-7rem)] md:w-[390px] md:p-6"
    >
      <div className="kicker flex items-center justify-between gap-2">
        <span className="flex min-w-0 items-center gap-2"><span className="text-leaf">01</span> <span className="truncate">{t('locate')}<span className="hidden sm:inline"> · {t('punjabOnly')}</span></span></span>
        <button onClick={() => setGuide(!guide)} className="flex items-center gap-1 rounded-full px-2 py-1 text-bone/55 hover:bg-white/5 hover:text-bone" aria-label={t('howTo')}>
          <HelpCircle size={15} /> <span className="normal-case tracking-normal">{t('help')}</span>
        </button>
      </div>
      <h2 className={`mt-2 font-semibold leading-tight tracking-tight ${drawing && vertices.length ? 'text-[22px] md:text-[30px]' : 'text-[26px] md:text-[30px]'}`}>{closed ? t('captured') : drawing ? t('trace') : t('whereFarm')}</h2>

      {guide && !closed && <Guide onClose={closeGuide} />}

      {!closed && (
        <div className={`mt-4 space-y-2 ${drawing && vertices.length ? 'hidden md:block' : ''}`}>
          <PlaceSearch onPlace={p.onPlace} />
          <button onClick={locate} className="btn-ghost w-full justify-center py-2.5">
            {locating ? <Loader2 size={15} className="animate-spin" /> : <LocateFixed size={15} />} {t('myLocation')}
          </button>
        </div>
      )}

      {!drawing && !closed && (
        <div className="mt-3 grid grid-cols-2 gap-2">
          <button onClick={p.onDraw} className="btn-primary justify-center py-3.5 text-[15px]"><Pentagon size={17} /> {t('drawField')}</button>
          <button onClick={p.onDemo} className="btn-ghost justify-center"><Sparkles size={15} /> {t('demoField')}</button>
        </div>
      )}

      {drawing && (
        <div className="mt-4 space-y-3">
          <div className={`items-start gap-3 rounded-xl border border-leaf/20 bg-leaf/[0.06] p-3.5 text-[14px] leading-relaxed text-bone/80 ${vertices.length ? 'hidden md:flex' : 'flex'}`}>
            <MousePointerClick size={18} className="mt-0.5 shrink-0 text-leaf" /><span>{t('drawHint')}</span>
          </div>
          <div className="flex items-center justify-between rounded-xl border border-white/10 bg-white/[0.03] px-3.5 py-2.5 text-[14px]">
            <span className="text-bone/70">{t('corners')}</span>
            <span className="flex items-center gap-1.5">
              {[0, 1, 2, 3].map((i) => <i key={i} className={`h-3 w-3 rounded-full ${i < vertices.length ? 'bg-leaf' : 'bg-white/15'}`} />)}
              <span className="num ml-1 text-bone">{vertices.length}</span>
            </span>
          </div>
          {vertices.length >= 3 && <div className="text-center text-[13px] text-leaf">{t('tapDone')}</div>}
          <div className="grid grid-cols-3 gap-2">
            <button onClick={p.onUndo} disabled={!vertices.length} className="btn-ghost justify-center px-2 py-3 disabled:opacity-30"><Undo2 size={15} /> {t('undo')}</button>
            <button onClick={p.onClear} disabled={!vertices.length} className="btn-ghost justify-center px-2 py-3 disabled:opacity-30"><X size={15} /> {t('clear')}</button>
            <button onClick={p.onFinish} disabled={vertices.length < 3} className="btn-primary justify-center px-2 py-3 disabled:opacity-30"><Check size={16} /> {t('done')}</button>
          </div>
          <button onClick={p.onDemo} className="w-full text-center text-[12.5px] text-bone/45 hover:text-bone/80">{t('demoField')} →</button>
        </div>
      )}

      {area && (
        <div className="mt-5 grid grid-cols-3 gap-px overflow-hidden rounded-xl border border-white/10 bg-white/10">
          {[[area.acre, t('acres'), 2], [area.kanal, t('kanal'), 1], [area.ha, t('hectares'), 2]].map(([v, l, d]) => (
            <div key={l} className="bg-ink-900/80 px-3 py-2.5">
              <div className="num text-[20px] text-bone">{v.toFixed(d)}</div>
              <div className="text-[11.5px] text-bone/50">{l}</div>
            </div>
          ))}
        </div>
      )}

      {closed && (
        <div className="mt-5 space-y-4">
          {auto?.loading && (
            <div className="flex items-center gap-2 rounded-xl border border-white/10 bg-white/[0.03] p-3 text-[13px] text-bone/60"><Loader2 size={14} className="animate-spin text-leaf" /> {t('detecting')}</div>
          )}
          {showAuto && (
            <div className="rounded-2xl border border-leaf/25 bg-leaf/[0.05] p-3.5">
              <div className="mb-2 flex items-center justify-between">
                <span className="kicker flex items-center gap-1.5 text-leaf"><Sparkles size={12} /> {t('autoDetected')}</span>
                <button onClick={() => setEditing(true)} className="chip hover:border-white/25"><Pencil size={11} /> {t('change')}</button>
              </div>
              <div className="flex items-start gap-3 py-1.5">
                <CalendarRange size={18} className="mt-0.5 shrink-0 text-leaf" />
                <div><div className="text-[16px] text-bone">{t(p.season)} <span className="text-[12px] text-bone/45">{SEASONS[p.season].span}</span></div>
                  <div className="text-[11.5px] text-bone/45">{t('autoSeason')}</div></div>
              </div>
              <div className="flex items-start gap-3 py-1.5">
                <Droplets size={18} className="mt-0.5 shrink-0 text-sky" />
                <div><div className="text-[16px] text-bone">{t(p.irrigation)}</div>
                  {auto.irrigated_share != null && <div className="text-[11.5px] text-bone/45"><span className="num">{Math.round(auto.irrigated_share * 100)}%</span> {t('autoWater')} {auto.district}</div>}</div>
              </div>
            </div>
          )}
          {!showAuto && !auto?.loading && (<>
          <div>
            <div className="mb-2 text-[13px] text-bone/60"><span className="num text-leaf">02</span> {t('seasonQ')}</div>
            <Segmented value={p.season} onChange={p.onSeason}
              options={Object.entries(SEASONS).map(([k, s]) => ({ value: k, label: t(k), sub: s.span }))} />
          </div>
          <div>
            <div className="mb-2 text-[13px] text-bone/60"><span className="num text-leaf">03</span> {t('waterQ')}</div>
            <Segmented value={p.irrigation} onChange={p.onIrrigation} size="sm"
              options={['rainfed', 'partial', 'assured'].map((k) => ({ value: k, label: t(k) }))} />
          </div>
          </>)}
          <div>
            <div className="mb-2 text-[13px] text-bone/60"><span className="num text-leaf">04</span> {t('goalQ')}</div>
            <div className="grid grid-cols-2 gap-1.5">
              {['balanced', 'profit', 'water', 'low_cost'].map((k) => (
                <button key={k} onClick={() => p.onObjective(k)}
                  className={`rounded-xl border px-3 py-2.5 text-[13.5px] transition ${p.objective === k ? 'border-leaf bg-leaf/15 text-leaf' : 'border-white/10 text-bone/70 hover:border-white/25'}`}>{t(k)}</button>
              ))}
            </div>
          </div>
          <div className="sticky -bottom-5 z-10 -mx-5 border-t border-white/[0.06] bg-ink-900/95 px-5 pb-5 pt-3 backdrop-blur-md md:static md:mx-0 md:border-0 md:bg-transparent md:p-0 md:backdrop-blur-none">
            <button onClick={p.onAnalyze} className="btn-primary group w-full justify-center py-4 text-[16px] shadow-lg">
              <Radar size={18} className="transition-transform group-hover:rotate-45" /> {t('analyse')}
            </button>
          </div>
          <button onClick={p.onDraw} className="w-full text-center text-[12.5px] text-bone/45 hover:text-bone/80">{t('redraw')}</button>
        </div>
      )}
    </motion.aside>
  )
}
