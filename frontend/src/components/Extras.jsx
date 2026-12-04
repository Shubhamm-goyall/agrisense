import { motion } from 'framer-motion'
import { AlertTriangle, BookOpen, CalendarDays, CheckCircle2, Droplets, FlaskConical, Info, Printer, Share2, Sprout, Store, Wheat } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { inr, shortDate, useLang } from '../lib/i18n.jsx'

const CAT = {
  irrigation: 'f_water', win_temp: 'f_temp', win_tmax: 'f_temp', win_tmin: 'f_temp', ann_temp: 'f_temp', coldest: 'f_temp', hottest: 'f_temp',
  win_rain: 'f_rain', ann_rain: 'f_rain', monsoon_share: 'f_rain', win_rh: 'f_rain', win_solar: 'f_sun', win_months: 'f_season',
}
const catOf = (f) => CAT[f] || 'f_soil'

/* ------------------------------------------------------------ why (SHAP) */
export function WhyChips({ crop }) {
  const { t } = useLang()
  const cats = useMemo(() => {
    const acc = {}
    for (const w of crop.why || []) acc[catOf(w.feature)] = (acc[catOf(w.feature)] || 0) + w.impact
    return Object.entries(acc).sort((a, b) => Math.abs(b[1]) - Math.abs(a[1])).slice(0, 3)
  }, [crop])
  if (!cats.length) return null
  return (
    <div className="mt-3 flex flex-wrap items-center gap-1.5">
      <span className="text-[12px] text-bone/50">{t('why')}:</span>
      {cats.map(([k, v]) => (
        <span key={k} className={`chip ${v >= 0 ? 'border-leaf/30 text-leaf' : 'border-ember/30 text-ember'}`}>{v >= 0 ? '✓' : '✗'} {t(k)}</span>
      ))}
    </div>
  )
}

export function WhyBars({ crop }) {
  const max = Math.max(0.01, ...(crop.why || []).map((w) => Math.abs(w.impact)))
  return (
    <div className="space-y-2">
      {(crop.why || []).map((w, i) => {
        const pos = w.impact >= 0
        return (
          <div key={w.feature} className="grid grid-cols-[1fr_1fr_44px] items-center gap-3 text-[12px]">
            <span className="truncate text-bone/65">{w.label} <span className="num text-bone/35">{w.value}{w.unit && ` ${w.unit}`}</span></span>
            <div className="relative h-[16px]">
              <div className="absolute inset-y-0 left-1/2 w-px bg-white/15" />
              <motion.div className={`absolute top-[2px] h-3 rounded-sm ${pos ? 'bg-leaf' : 'bg-ember'}`} style={pos ? { left: '50%' } : { right: '50%' }}
                initial={{ width: 0 }} animate={{ width: `${(Math.abs(w.impact) / max) * 50}%` }} transition={{ delay: i * 0.05, duration: 0.6 }} />
            </div>
            <span className={`num text-right text-[11px] ${pos ? 'text-leaf' : 'text-ember'}`}>{pos ? '+' : '−'}{Math.abs(w.impact).toFixed(2)}</span>
          </div>
        )
      })}
      <p className="pt-1 text-[11px] leading-relaxed text-bone/40">Permutation SHAP on the land-suitability model (log-odds). Green pushes this crop up for your field, orange pushes it down. Additive: base + contributions = model output.</p>
    </div>
  )
}

/* ------------------------------------------------------------ season calendar */
export const PRODUCT = {
  urea: { en: 'Urea', pa: 'ਯੂਰੀਆ', hi: 'यूरिया' },
  dap: { en: 'DAP', pa: 'DAP', hi: 'DAP' },
  ssp: { en: 'Single super phosphate', pa: 'ਸਿੰਗਲ ਸੁਪਰ ਫ਼ਾਸਫ਼ੇਟ', hi: 'सिंगल सुपर फ़ॉस्फ़ेट' },
  mop: { en: 'Muriate of potash', pa: 'ਮਿਊਰੇਟ ਆਫ਼ ਪੋਟਾਸ਼', hi: 'म्यूरेट ऑफ़ पोटाश' },
  urea_spray: { en: 'Urea for 2% spray', pa: '2% ਛਿੜਕਾਅ ਲਈ ਯੂਰੀਆ', hi: '2% छिड़काव के लिए यूरिया' },
}
const EV_ICON = { sow: Sprout, fertilizer: FlaskConical, irrigation: Droplets, harvest: Wheat }
const EV_COLOR = { sow: 'text-leaf', fertilizer: 'text-wheat', irrigation: 'text-sky', harvest: 'text-leaf' }

export function SeasonCalendar({ crop, compact, onSaveSowing }) {
  const { t, lang } = useLang()
  const cal = crop.calendar
  const [sown, setSown] = useState('') // farmer says "already sown on …": re-date every step from that day
  useEffect(() => setSown(''), [crop.id])
  if (!cal) return null
  const fmt = (d) => shortDate(d, lang)
  const today = new Date(); today.setHours(0, 0, 0, 0)
  const base = sown ? new Date(sown) : null
  const dated = cal.events.map((e) => ({ ...e, date: base ? new Date(base.getTime() + e.day * 86400000) : new Date(e.date) }))
  const nextIdx = dated.findIndex((e) => e.date >= today)
  const events = compact ? dated.filter((e) => e.type !== 'irrigation' || e.n <= 6) : dated
  return (
    <div>
      <div className="mb-3 flex flex-wrap items-center gap-2 rounded-xl border border-white/[0.07] bg-ink-900/50 p-2.5 text-[13px]">
        <Sprout size={15} className="text-leaf" />
        <span className="text-bone/65">{t('alreadySown')}</span>
        <input type="date" value={sown} max={today.toISOString().slice(0, 10)} onChange={(e) => setSown(e.target.value)}
          className="num rounded-lg border border-white/10 bg-white/[0.05] px-2 py-1 text-[13px] text-bone outline-none [color-scheme:dark] focus:border-leaf/50" />
        {sown && <button onClick={() => setSown('')} className="text-[12px] text-bone/45 hover:text-bone">✕</button>}
        {sown && onSaveSowing && (
          <button onClick={() => onSaveSowing(sown)} className="btn-primary ml-auto px-3 py-1.5 text-[12.5px]"><BookOpen size={13} /> {t('saveDiary')}</button>
        )}
      </div>
      <ol className="relative space-y-2 border-l border-white/10 pl-5">
        {events.map((e, i) => {
          const Icon = EV_ICON[e.type]
          const past = e.date < today
          const next = dated[nextIdx] === e
          return (
            <motion.li key={i} initial={{ opacity: 0, x: -8 }} animate={{ opacity: past ? 0.45 : 1, x: 0 }} transition={{ delay: i * 0.04 }}
              className={`relative ${next ? '-mx-2 rounded-xl bg-leaf/[0.08] px-2 py-1.5 ring-1 ring-leaf/30' : ''}`}>
              <span className={`absolute top-1 flex h-4 w-4 items-center justify-center rounded-full bg-ink-900 ring-1 ring-white/15 ${next ? '-left-[21px] top-2.5' : '-left-[29px]'}`}>
                {past ? <CheckCircle2 size={10} className="text-bone/50" /> : <Icon size={10} className={EV_COLOR[e.type]} />}
              </span>
              <div className="flex items-baseline gap-3">
                <span className="num w-14 shrink-0 text-[12px] text-bone/50">{fmt(e.date)}</span>
                <div className={`min-w-0 text-[14px] ${past ? 'line-through decoration-white/20' : ''}`}>
                  {next && <span className="mr-1.5 rounded-full bg-leaf px-1.5 py-0.5 text-[10.5px] font-medium text-ink-950 no-underline">{t('nextTask')}</span>}
                  <span className={EV_COLOR[e.type]}>{t(`ev_${e.type}`)}{e.type === 'irrigation' ? ` ${e.n}` : ''}</span>
                  {e.type === 'fertilizer' && (
                    <span className="text-bone/80"> — {e.items.map(([p, kg]) => `${PRODUCT[p]?.[lang] || p} ${kg} ${t('perAcreKg')}`).join(' + ')}
                      <span className="block text-[12px] text-bone/45">{e.when?.[lang] || e.when?.en}{e.alt && lang === 'en' ? ` (${e.alt})` : ''}</span>
                    </span>
                  )}
                </div>
              </div>
            </motion.li>
          )
        })}
      </ol>
      {crop.id === 'rice' && <p className="mt-3 text-[12.5px] text-sky/85">{t('ricePaani')}</p>}
      {cal.fert_ref && <p className="mt-3 flex gap-2 text-[11.5px] leading-relaxed text-bone/45"><Info size={12} className="mt-0.5 shrink-0" />{t('fertNote')} (PAU {cal.fert_ref.replace(/PAU-[RK] /, '')})</p>}
      {!cal.fert_ref && <p className="mt-3 text-[11.5px] text-bone/40">Fertiliser schedule not yet encoded for this crop — see the PAU Package of Practices.</p>}
    </div>
  )
}

/* ------------------------------------------------------------ weather alerts */
export function useAlerts(lat, lon, crop, season) {
  const [alerts, setAlerts] = useState(null)
  useEffect(() => {
    if (lat == null) return
    fetch('/api/alerts', { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ lat, lon, crop, season }) })
      .then((r) => r.json()).then(setAlerts).catch(() => setAlerts([]))
  }, [lat, lon, crop, season])
  return alerts
}

export function AlertsBanner({ alerts }) {
  const { t } = useLang()
  if (!alerts?.length) return null
  return (
    <div className="space-y-2">
      {alerts.map((a, i) => (
        <div key={i} className={`flex gap-2.5 rounded-2xl border p-3.5 text-[14px] leading-relaxed ${a.level === 'warn' ? 'border-ember/30 bg-ember/[0.08] text-ember' : a.level === 'ok' ? 'border-leaf/20 bg-leaf/[0.05] text-leaf/90' : 'border-sky/25 bg-sky/[0.06] text-sky'}`}>
          {a.level === 'ok' ? <CheckCircle2 size={17} className="mt-0.5 shrink-0" /> : <AlertTriangle size={17} className="mt-0.5 shrink-0" />}
          <span>{t(`al_${a.key}`)}{a.mm ? ` (${a.mm} mm)` : ''}{a.t != null ? ` (${Math.round(a.t)}°C)` : ''}</span>
        </div>
      ))}
    </div>
  )
}

/* ------------------------------------------------------------ mandi prices */
export function useMandi(ids) {
  const [data, setData] = useState({})
  const key = ids.join(',')
  useEffect(() => {
    if (!key) return
    fetch(`/api/mandi?crops=${key}`).then((r) => r.json()).then(setData).catch(() => setData({}))
  }, [key])
  return data
}

export function MandiLine({ price, msp }) {
  const { t } = useLang()
  if (!price?.available) return null
  return (
    <div className="flex items-center gap-3 rounded-2xl border border-white/[0.08] bg-ink-900/70 p-4">
      <Store size={22} className="shrink-0 text-wheat" />
      <div className="min-w-0 flex-1">
        <div className="text-[12.5px] leading-snug text-bone/55">{t(price.monthly ? 'mandiMonthly' : 'mandiToday')} · {price.scope === 'Punjab' ? t('inPunjab') : t('inIndia')}</div>
        <div className="mt-0.5 flex flex-wrap items-baseline gap-x-2">
          <span className="num text-[20px] text-bone">{inr(price.modal_median)}<span className="text-[12px] text-bone/45"> /q</span></span>
          {msp && <span className="text-[12px] text-bone/45">{t('vsMsp')} {inr(msp)}</span>}
        </div>
        <div className="num mt-0.5 text-[10.5px] text-bone/35">{price.date}</div>
      </div>
    </div>
  )
}

export function MandiCard({ price, msp }) {
  if (!price) return <p className="text-[12.5px] text-bone/45">Loading live prices…</p>
  if (!price.available) return <p className="text-[12.5px] text-bone/55">{price.error || 'No mandi arrivals reported today for this crop.'}</p>
  return (
    <div>
      <MandiLine price={price} msp={msp} />
      <div className="mt-3 space-y-1">
        {(price.markets || []).map((m) => (
          <div key={m.market + m.variety} className="flex justify-between text-[12px]">
            <span className="text-bone/65">{m.market} <span className="text-bone/35">· {m.district}{m.variety ? ` · ${m.variety}` : ''}</span></span>
            <span className="num text-bone/80">{inr(m.modal)}</span>
          </div>
        ))}
      </div>
      <p className="mt-2 text-[11px] text-bone/40">{price.monthly
        ? `${price.source}. The live daily feed did not respond, so this is the latest official monthly average.`
        : `${price.source} · median of ${price.n} latest record(s)${price.scope !== 'Punjab' ? ' · no Punjab arrivals today, showing all-India' : ''}.`}</p>
    </div>
  )
}

/* ------------------------------------------------------------ share & print */
export function ShareBar({ text, onPrint }) {
  const { t } = useLang()
  return (
    <div className="grid grid-cols-2 gap-2">
      <a href={`https://wa.me/?text=${encodeURIComponent(text)}`} target="_blank" rel="noreferrer"
        className="flex items-center justify-center gap-2 rounded-full border border-white/15 bg-white/[0.05] px-3 py-3 text-center text-[13px] leading-tight text-bone/85 transition hover:border-white/35"><Share2 size={15} className="shrink-0 text-leaf" /> {t('share')}</a>
      <button onClick={onPrint}
        className="flex items-center justify-center gap-2 rounded-full border border-white/15 bg-white/[0.05] px-3 py-3 text-center text-[13px] leading-tight text-bone/85 transition hover:border-white/35"><Printer size={15} className="shrink-0 text-leaf" /> {t('print')}</button>
    </div>
  )
}

export function PrintReport({ rec, crop, events, area, season, cropName, t, yearPlan, alts }) {
  const top = crop || rec.ranked[0]
  const best = rec.ranked[0]
  const place = events.place?.data || {}
  const shc = events.shc?.data
  const a = area?.acre || 1
  const sp = top.sowing || {}
  const f = top.forecast || {}
  const q = (v) => Math.round(v).toLocaleString('en-IN')
  const rs = (v) => `₹${q(v)}`
  const sowText = ['open', 'late', 'very_late'].includes(sp.status)
    ? `Sow now (${sp.status.replace('_', ' ')}), until ${sp.deadline}${sp.varieties ? ` · varieties: ${sp.varieties}` : ''}${sp.penalty_q_acre > 0 ? ` · ≈${sp.penalty_q_acre} q/acre less than on-time sowing (PAU)` : ''}`
    : sp.status === 'missed' ? `This year's window has passed; next from ${sp.date}` : `Sow from ${sp.date} (window ${sp.start}–${sp.end})`
  return (
    <div id="print-report" className="hidden bg-white p-10 text-[11.5pt] leading-relaxed text-black print:block">
      <h1 className="text-[22pt] font-bold">AgriSense field report</h1>
      <p>{[place.village, place.district, place.state].filter(Boolean).join(', ')} · {a.toFixed(2)} acres · {season} season · printed {new Date().toLocaleDateString('en-GB')}</p>
      <hr className="my-3" />
      <h2 className="mt-3 text-[15pt] font-bold">{top.id === best.id ? 'Recommended' : 'Chosen crop'}: {top.name} ({cropName(top)}){top.id !== best.id ? ` — best match for this field: ${best.name}` : ''}</h2>
      <p><b>When to sow:</b> {sowText}{sp.ref ? ` [${sp.ref}]` : ''}</p>
      <p><b>Expected harvest on this field:</b> {q(top.yield_lo_q_acre * a)}–{q(top.yield_hi_q_acre * a)} quintals (most likely {q(top.yield_q_acre * a)}; {top.yield_q_acre} q/acre)</p>
      <p><b>Profit at MSP:</b> {top.econ ? `${rs(top.econ.profit_acre)}/acre · ${rs(top.econ.profit_acre * a)} for the field` : 'no MSP for this crop'}</p>
      <p><b>Water:</b> {top.water.irrigations} irrigations · {top.water.irrigation_mm} mm · ≈{(top.water.irrigation_mm * 4.047 * a / 100).toFixed(1)} lakh litres for the field</p>
      {f.covered?.length > 0 && (
        <p><b>6-month forecast (ECMWF SEAS5):</b> {f.temp_anom > 0 ? '+' : ''}{f.temp_anom} °C and {f.rain_anom_mm > 0 ? '+' : ''}{f.rain_anom_mm} mm rain vs normal over the crop's months{f.signals?.length ? ` · ${f.signals.join(', ').replace('heat_grainfill', 'heat risk at grain filling')}` : ''} · irrigation need {top.water.irrigation_mm} mm (normal year {f.irrigation_mm_normal} mm) · yield effect {f.yield_change_pct}%</p>
      )}
      <h3 className="mt-4 font-bold">Season plan</h3>
      <table className="mt-1 w-full border-collapse text-[10pt]"><tbody>
        {top.calendar?.events.map((e, i) => (
          <tr key={i} className="border-b"><td className="py-1 pr-3">{e.date}</td><td className="pr-3">{e.type}</td>
            <td>{e.type === 'fertilizer' ? `${e.items.map(([p, kg]) => `${p.toUpperCase()} ${kg} kg/acre`).join(' + ')} — ${e.when?.en}` : e.type === 'irrigation' ? `#${e.n}` : ''}</td></tr>
        ))}
      </tbody></table>
      {top.water_saving?.length > 0 && (<><h3 className="mt-4 font-bold">Save water on this field</h3>
        <ul>{top.water_saving.filter((m) => m.suitable).slice(0, 3).map((m) => (
          <li key={m.id}>{m.name.en}{m.pct ? ` — saves ${Math.round(m.pct[0] * 100)}${m.pct[1] !== m.pct[0] ? `–${Math.round(m.pct[1] * 100)}` : ''}% (≈${(m.m3_acre[0] * a / 100).toFixed(1)} lakh L)` : ' — saves water'} [{m.ref}]</li>))}</ul></>)}
      {yearPlan?.slots?.length > 0 && (<><h3 className="mt-4 font-bold">Next 12 months on this field</h3>
        <ul>{yearPlan.slots.map((sl, i) => <li key={i}>{sl.empty ? `${sl.season}: no crop fits before the next season` : `${sl.season}: ${sl.crop.name}, sow ${sl.sowing.date}, harvest ≈${sl.harvest}, ${q(sl.yield_lo_q_acre * a)}–${q(sl.yield_hi_q_acre * a)} q`}</li>)}</ul></>)}
      {alts?.seasons && (<><h3 className="mt-4 font-bold">Alternatives to wheat and paddy (next season, per acre vs MSP crop)</h3>
        <ul>{['Rabi', 'Kharif'].map((k) => alts.seasons[k]).filter(Boolean).flatMap((s) => s.options.filter((o) => o.profit_acre != null).slice(0, 3).map((o) => (
          <li key={s.season + o.id}>{s.season}, instead of {s.base.name}: {o.name} {o.vs_base >= 0 ? '+' : '−'}{rs(Math.abs(o.vs_base))} (bad year {rs(o.profit_low_acre)} vs {rs(s.base.profit_low_acre)}), water {o.water_vs_base_mm > 0 ? '+' : ''}{o.water_vs_base_mm} mm</li>)))}</ul></>)}
      <h3 className="mt-4 font-bold">Other options this season</h3>
      <ul>{rec.ranked.filter((c) => c.id !== top.id).slice(0, 4).map((c) => <li key={c.id}>{c.name}: {c.yield_lo_q_acre}–{c.yield_hi_q_acre} q/acre, {c.econ ? `${rs(c.econ.profit_acre)}/acre` : 'no MSP'}, {c.water.irrigations} irrigations{c.sowing?.status === 'missed' ? ` (next window ${c.sowing.date})` : ''}</li>)}</ul>
      {shc && (<><h3 className="mt-4 font-bold">Soil Health Card tests near the field</h3>
        <p>{shc.samples} tests ({shc.level === 'nearby' ? `${shc.n_villages} villages within ${shc.label}` : shc.label}), {shc.years}. Common shortages: {shc.concerns.map((c) => `${c.name} (${Math.round(c.bad_share * 100)}% of tests)`).join(', ') || 'none'}.</p></>)}
      <p className="mt-6 text-[9pt]">Decision support from public data: Govt. APY statistics, NASA POWER, SoilGrids, Sentinel-2, ECMWF SEAS5, Soil Health Card, Agmarknet, FAO GAEZ, PAU Package of Practices, MSP 2026-27. Confirm with your Krishi Vigyan Kendra before sowing. {t('disclaimer')}</p>
    </div>
  )
}
