import { motion } from 'framer-motion'
import { Droplets, Globe2, Loader2, MapPinned, ShieldAlert, Sprout, TrendingUp } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { fmt } from '../lib/agro.js'
import { inr, shortDate, useLang } from '../lib/i18n.jsx'
import CropIcon from './CropIcon.jsx'

/** Alternatives to wheat / paddy for this field — real data only (climate twins, FAO GAEZ, mandi history). */
export function useAlternatives(field, place, irrigation, objective) {
  const [data, setData] = useState(null)
  useEffect(() => {
    if (!field) return
    let live = true
    setData(null)
    fetch('/api/alternatives', {
      method: 'POST', headers: { 'content-type': 'application/json' },
      body: JSON.stringify({ lat: field.centroid[1], lon: field.centroid[0], place, irrigation, objective }),
    }).then((r) => r.json()).then((d) => live && setData(d)).catch(() => live && setData({ error: true }))
    return () => { live = false }
  }, [field, irrigation, objective]) // eslint-disable-line react-hooks/exhaustive-deps
  return data
}

const lakhL = (mm, acres) => (mm * 4.047 * acres) / 100

function Spark({ series, msp }) {
  const ys = Object.entries(series || {})
  if (ys.length < 2) return null
  const vals = ys.map(([, v]) => v).concat(msp ? [msp] : [])
  const lo = Math.min(...vals) * 0.9, hi = Math.max(...vals) * 1.05
  const x = (i) => (i / (ys.length - 1)) * 100
  const y = (v) => 30 - ((v - lo) / (hi - lo)) * 28
  return (
    <svg viewBox="0 0 100 32" className="h-10 w-full" preserveAspectRatio="none">
      {msp && <line x1="0" x2="100" y1={y(msp)} y2={y(msp)} stroke="#f3c969" strokeDasharray="2 2" strokeWidth="0.6" />}
      <polyline fill="none" stroke="#7dd3fc" strokeWidth="1.4" points={ys.map(([, v], i) => `${x(i)},${y(v)}`).join(' ')} />
      {ys.map(([yr, v], i) => <circle key={yr} cx={x(i)} cy={y(v)} r="1.3" fill="#7dd3fc" />)}
    </svg>
  )
}

function Bar({ label, a, b, fmtv, better }) {
  const max = Math.max(Math.abs(a), Math.abs(b), 1)
  const good = better === 'up' ? b >= a : b <= a
  return (
    <div className="text-[12.5px]">
      <div className="mb-1 flex flex-col gap-0.5 text-bone/60 sm:flex-row sm:justify-between sm:gap-3"><span className="leading-snug">{label}</span>
        <span className={`num whitespace-nowrap ${good ? 'text-leaf' : 'text-ember'}`}>{fmtv(b)} <span className="text-bone/40">vs {fmtv(a)}</span></span></div>
      <div className="space-y-1">
        <div className="h-1.5 rounded-full bg-white/[0.06]"><div className="h-full rounded-full bg-white/25" style={{ width: `${Math.max(2, (Math.abs(a) / max) * 100)}%` }} /></div>
        <motion.div className="h-1.5 rounded-full bg-white/[0.06]"><motion.div className={`h-full rounded-full ${good ? 'bg-leaf' : 'bg-ember'}`} animate={{ width: `${Math.max(2, (Math.abs(b) / max) * 100)}%` }} transition={{ duration: 0.4 }} /></motion.div>
      </div>
    </div>
  )
}

export default function Diversify({ data, acres }) {
  const { t, lang, cropName } = useLang()
  const [season, setSeason] = useState('Rabi')
  const [pick, setPick] = useState(null)
  const [share, setShare] = useState(25)
  const s = data?.seasons?.[season]
  useEffect(() => { setPick(s?.options?.find((o) => o.profit_acre != null)?.id || null) }, [s])
  const a = acres || 1
  const opt = s?.options?.find((o) => o.id === pick)
  const mix = useMemo(() => {
    if (!s || !opt || opt.profit_acre == null) return null
    const k = share / 100, b = s.base
    return {
      allBase: { profit: b.profit_acre * a, low: b.profit_low_acre * a, water: lakhL(b.irrigation_mm, a) },
      mixed: {
        profit: a * ((1 - k) * b.profit_acre + k * opt.profit_acre),
        low: a * ((1 - k) * b.profit_low_acre + k * opt.profit_low_acre),
        water: lakhL((1 - k) * b.irrigation_mm + k * opt.irrigation_mm, a),
      },
    }
  }, [s, opt, share, a])

  if (!data) return <div className="flex items-center gap-2 text-[13px] text-bone/55"><Loader2 size={15} className="animate-spin text-leaf" /> {t('altLoading')}</div>
  if (data.error || !s) return <p className="text-[13px] text-bone/55">{t('altFailed')}</p>
  const base = s.base
  const noPrices = s.options.every((o) => !o.price)

  return (
    <div className="space-y-4">
      <p className="text-[13.5px] leading-relaxed text-bone/70">{t('altIntro')}</p>
      <div className="grid grid-cols-2 gap-1.5">
        {['Rabi', 'Kharif'].map((k) => (
          <button key={k} onClick={() => setSeason(k)}
            className={`rounded-xl border px-3 py-2.5 text-[13.5px] ${season === k ? 'border-leaf bg-leaf/15 text-leaf' : 'border-white/10 text-bone/70'}`}>
            {t(k)} · {t('insteadOf')} {cropName(data.seasons[k].base)}
          </button>
        ))}
      </div>
      <div className="num text-[11.5px] text-bone/45">{t('altNextSeason')} {shortDate(s.planning_from, lang, true)} · {cropName(base)}: {fmt(base.yield_q_acre, 1)} q/acre × MSP {inr(base.price.typical)} → {inr(base.profit_acre)}/acre</div>
      {noPrices && <div className="rounded-xl border border-wheat/30 bg-wheat/[0.06] p-3 text-[12.5px] text-wheat">{t('altNoPrices')}</div>}

      <div className="space-y-2">
        {s.options.map((o) => {
          const sel = o.id === pick
          const dv = o.vs_base
          return (
            <button key={o.id} onClick={() => setPick(o.id)} disabled={o.profit_acre == null}
              className={`w-full rounded-2xl border p-3.5 text-left transition ${sel ? 'border-leaf/50 bg-leaf/[0.07]' : 'border-white/[0.07] bg-ink-900/60 hover:border-white/20'} ${o.profit_acre == null ? 'opacity-60' : ''}`}>
              <div className="flex items-start gap-3">
                <span className="flex w-8 shrink-0 justify-center pt-0.5"><CropIcon crop={o} size={26} /></span>
                <div className="min-w-0 flex-1">
                  <div className="flex items-start justify-between gap-2">
                    <div className="text-[16px] leading-snug text-bone">{cropName(o)}</div>
                    {o.profit_acre != null && (
                      <div className="shrink-0 text-right">
                        <div className={`num text-[15px] ${dv >= 0 ? 'text-leaf' : 'text-ember'}`}>{dv >= 0 ? '+' : '−'}{inr(Math.abs(dv))}</div>
                        <div className="text-[10.5px] text-bone/40">{t('vsBaseAcre')}</div>
                      </div>
                    )}
                  </div>
                  <div className="num mt-0.5 text-[11.5px] text-bone/50">
                    {o.yield_q_acre ? `${fmt(o.yield_q_acre, 1)} q/acre` : '—'}
                    {o.price ? ` · ${inr(o.price.typical)}/q (${o.price.years})` : ''}
                    {o.months ? ` · ${fmt(o.months, 1)} ${t('monthsShort')}` : ''}
                  </div>
                  {o.profit_acre == null && <div className="mt-1 text-[11.5px] leading-snug text-bone/45">{o.gross_acre ? `${t('grossOnly')} ${inr(o.gross_acre)}` : !o.yield_q_acre ? t('notEnoughData') : t('noPriceYet')}</div>}
                </div>
              </div>
              <div className="mt-2 flex flex-wrap gap-1.5 text-[11px]">
                {o.twins && <span className={`chip ${o.twins.n >= 3 ? 'border-leaf/30 text-leaf' : ''}`}><MapPinned size={11} /> {o.twins.n}/{o.twins.of} {t('twinsGrow')}</span>}
                {o.gaez && <span className={`chip ${o.gaez.suitable ? '' : 'border-ember/30 text-ember'}`}><Globe2 size={11} /> FAO {o.gaez.suitable ? `${o.gaez.t_ha_dw} t/ha` : t('faoNo')}</span>}
                {o.water_vs_base_mm != null && <span className={`chip ${o.water_vs_base_mm <= 0 ? 'border-sky/30 text-sky' : 'border-ember/30 text-ember'}`}><Droplets size={11} /> {o.water_vs_base_mm <= 0 ? '−' : '+'}{Math.abs(o.water_vs_base_mm)} mm</span>}
                {o.profit_low_acre != null && o.profit_low_acre < 0 && <span className="chip border-ember/30 text-ember"><ShieldAlert size={11} /> {t('lossBadYear')}</span>}
                {o.district_area_ha && <span className="chip"><Sprout size={11} /> {o.district_area_ha.toLocaleString('en-IN')} ha {t('inYourDistrict')}</span>}
              </div>
            </button>
          )
        })}
      </div>

      {opt && mix && (
        <div className="rounded-2xl border border-leaf/25 bg-ink-900/70 p-4">
          <div className="flex items-start justify-between gap-3 text-[14px]">
            <span className="leading-snug text-bone/80"><b className="text-bone">{100 - share}%</b> {cropName(base)} + <b className="text-leaf">{share}%</b> {cropName(opt)}</span>
            <span className="num shrink-0 whitespace-nowrap text-[12px] text-bone/45">{fmt(a * share / 100, 2)} {t('acres')}</span>
          </div>
          <input type="range" min="0" max="100" step="5" value={share} onChange={(e) => setShare(+e.target.value)}
            className="mt-3 w-full accent-[#c8f169]" aria-label="share" />
          <div className="mt-3 space-y-3">
            <Bar label={t('mixExpected')} a={mix.allBase.profit} b={mix.mixed.profit} fmtv={inr} better="up" />
            <Bar label={t('mixBadYear')} a={mix.allBase.low} b={mix.mixed.low} fmtv={inr} better="up" />
            <Bar label={t('mixWater')} a={mix.allBase.water} b={mix.mixed.water} fmtv={(v) => `${fmt(v, 1)} ${t('lakhL')}`} better="down" />
          </div>
          <p className="mt-3 text-[11.5px] leading-relaxed text-bone/50">{t('mixNote')}</p>
          {opt.follow && <p className="mt-2 text-[12.5px] text-leaf/85">{opt.follow[lang] || opt.follow.en}</p>}
          {opt.price?.series && (
            <div className="mt-3">
              <div className="flex justify-between gap-3 text-[11px] text-bone/45"><span>{t('priceHistory')} · {opt.price.commodity}</span><span className="num shrink-0 whitespace-nowrap">{inr(opt.price.low)}–{inr(opt.price.high)}/q</span></div>
              <Spark series={opt.price.series} msp={opt.msp} />
            </div>
          )}
          <div className="mt-2 space-y-0.5 text-[10.5px] leading-relaxed text-bone/35">
            <div>Yield: {opt.yield_src}{opt.model ? '' : ` · ${opt.yield_band}`}</div>
            <div>Cost: {opt.cost_src} → {inr(opt.cost_acre)}/acre</div>
            {opt.price && (opt.price.official
              ? <div>Price: {opt.price.source}, {opt.price.state} monthly average, {opt.price.months} months ({opt.price.years}), median of each year</div>
              : <div>Price: Agmarknet, {opt.price.state} mandis, {opt.price.markets} markets, {opt.price.sampled} prices sampled from {opt.price.archive?.toLocaleString('en-IN')} records</div>)}
            {opt.sowing?.ref && <div>Sowing: {opt.sowing.ref}</div>}
          </div>
        </div>
      )}

      <div>
        <div className="kicker mb-2 flex items-center gap-2"><TrendingUp size={12} className="text-leaf" /> {t('twinsTitle')}</div>
        <div className="space-y-1.5">
          {data.twins.twins.slice(0, 6).map((tw) => (
            <div key={tw.key} className="rounded-xl border border-white/[0.06] bg-ink-900/50 px-3 py-2">
              <div className="flex justify-between text-[13px]"><span className="text-bone">{tw.district}, <span className="text-bone/50">{tw.state}</span></span>
                <span className="num text-[11px] text-bone/45">{Math.round(tw.similarity * 100)}% {t('similar')}</span></div>
              <div className="mt-1 flex flex-wrap gap-x-2 text-[11px] text-bone/50">
                {tw.mix.slice(0, 6).map((m) => <span key={m.crop}>{m.crop} {m.share >= 0.01 ? `${Math.round(m.share * 100)}%` : '<1%'}</span>)}
              </div>
            </div>
          ))}
        </div>
        <p className="mt-2 text-[10.5px] leading-relaxed text-bone/35">{t('twinsNote')} {data.sources.twins}. FAO: {data.sources.gaez}.</p>
      </div>
    </div>
  )
}
