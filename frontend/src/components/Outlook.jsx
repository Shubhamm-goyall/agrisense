import { motion } from 'framer-motion'
import { CloudRain, Droplets, Thermometer, TrendingDown, TrendingUp, Minus, Wheat, Zap } from 'lucide-react'
import { fmt } from '../lib/agro.js'
import { inr, monthName, useLang } from '../lib/i18n.jsx'

const ease = [0.2, 0.7, 0.2, 1]
const L = (o, lang) => (o ? o[lang] || o.en : '')

/* ---------------------------------------------------------------- expected harvest on THIS field */
export function YieldCard({ crop, acres, compact = false }) {
  const { t } = useLang()
  const a = acres || 1
  const lo = crop.yield_lo_q_acre * a
  const hi = crop.yield_hi_q_acre * a
  const mid = crop.yield_q_acre * a
  const f = crop.forecast
  const ch = f?.covered?.length ? f.yield_change_pct : null
  const Trend = ch == null || Math.abs(ch) < 2 ? Minus : ch > 0 ? TrendingUp : TrendingDown
  // position of the most-likely value inside the lo-hi bar
  const pos = hi > lo ? ((mid - lo) / (hi - lo)) * 100 : 50
  return (
    <div className="rounded-2xl border border-white/[0.08] bg-ink-900/70 p-4">
      <div className="flex items-center gap-2 text-[13px] text-bone/60"><Wheat size={16} className="text-leaf" /> {t('harvestField')}</div>
      <div className="mt-2 flex flex-wrap items-baseline gap-x-2">
        <span className="num text-[34px] leading-none text-bone">{fmt(lo, 0)}–{fmt(hi, 0)}</span>
        <span className="text-[15px] text-bone/70">{t('quintals')}</span>
        <span className="num text-[12.5px] text-bone/45">{t('onAcres')} {a.toFixed(2)} {t('acres')}</span>
      </div>
      <div className="relative mt-3 h-2.5 rounded-full bg-gradient-to-r from-leaf/25 via-leaf/60 to-leaf/25">
        <motion.div initial={{ left: '50%', opacity: 0 }} animate={{ left: `${pos}%`, opacity: 1 }} transition={{ duration: 0.8, ease }}
          className="absolute -top-1 h-[18px] w-[3px] -translate-x-1/2 rounded-full bg-bone" />
      </div>
      <div className="num mt-1.5 flex justify-between text-[11px] text-bone/45">
        <span>{fmt(crop.yield_lo_q_acre, 1)} q/acre</span>
        <span className="hidden text-bone/75 sm:inline">{t('likely')}: {fmt(mid, 0)} q · {fmt(crop.yield_q_acre, 1)} q/acre</span>
        <span>{fmt(crop.yield_hi_q_acre, 1)} q/acre</span>
      </div>
      <div className="mt-2 text-[13px] text-bone/75 sm:hidden">{t('likely')}: <span className="num text-bone">{fmt(mid, 0)} q</span> <span className="num text-bone/45">({fmt(crop.yield_q_acre, 1)} q/acre)</span></div>
      {!compact && <div className="mt-1 text-[11px] text-bone/40">{t('yieldRangeNote')}</div>}
      <div className="mt-3 flex flex-wrap items-center gap-2 text-[12.5px]">
        {ch != null && (
          <span className={`chip ${Math.abs(ch) < 2 ? '' : ch > 0 ? 'border-leaf/40 text-leaf' : 'border-ember/40 text-ember'}`}>
            <Trend size={12} /> {Math.abs(ch) < 2 ? t('vsNormalSame') : `${Math.abs(ch).toFixed(0)}% ${ch > 0 ? t('vsNormalUp') : t('vsNormalDown')}`}
          </span>
        )}
        {crop.econ && (
          <span className="chip border-wheat/30 text-wheat">{t('incomeField')}: {inr(crop.econ.profit_acre * a)}</span>
        )}
      </div>
    </div>
  )
}

/* ---------------------------------------------------------------- 6-month seasonal outlook */
export function OutlookCard({ outlook, crop }) {
  const { t, lang } = useLang()
  if (!outlook?.months?.length) return null
  const covered = new Set(crop.forecast?.covered || [])
  const months = outlook.months.map((m) => {
    const key = `${m.year}-${String(m.month).padStart(2, '0')}`
    const n = outlook.normals?.[key] || {}
    return { ...m, key, normalRain: n.rain, inField: covered.has(key) }
  })
  const maxRain = Math.max(10, ...months.map((m) => Math.max(m.normalRain || 0, (m.normalRain || 0) + m.rain_anom)))
  const sig = crop.forecast?.signals || []
  const f = crop.forecast
  return (
    <div>
      <div className="grid grid-cols-6 gap-1.5">
        {months.map((m, i) => {
          const fc = Math.max(0, (m.normalRain || 0) + m.rain_anom)
          const warm = m.temp_anom >= 0.5, cool = m.temp_anom <= -0.5
          return (
            <div key={m.key} className={`relative rounded-xl border px-1.5 pb-2 pt-2 text-center ${m.inField ? 'border-leaf/40 bg-leaf/[0.07]' : 'border-white/[0.06] bg-white/[0.02]'}`}>
              <div className="text-[12px] text-bone/75">{monthName(m.month, lang)}</div>
              <div className={`num mt-1 text-[12.5px] ${warm ? 'text-ember' : cool ? 'text-sky' : 'text-bone/60'}`}>
                {m.temp_anom > 0 ? '+' : ''}{m.temp_anom.toFixed(1)}°
              </div>
              <div className="mx-auto mt-2 flex h-14 w-full items-end justify-center gap-[3px]">
                <div className="w-2 rounded-t bg-white/15" style={{ height: `${((m.normalRain || 0) / maxRain) * 100}%` }} title="normal" />
                <motion.div className="w-2 rounded-t bg-sky" initial={{ height: 0 }} animate={{ height: `${(fc / maxRain) * 100}%` }} transition={{ delay: i * 0.05, duration: 0.6, ease }} />
              </div>
              <div className={`num mt-1 text-[10.5px] ${m.rain_anom > 3 ? 'text-sky' : m.rain_anom < -3 ? 'text-wheat' : 'text-bone/40'}`}>
                {m.rain_anom > 0 ? '+' : ''}{Math.round(m.rain_anom)} mm
              </div>
              {m.inField && <div className="absolute -top-2 left-1/2 h-1.5 w-1.5 -translate-x-1/2 rounded-full bg-leaf" />}
            </div>
          )
        })}
      </div>
      <div className="mt-2 flex flex-wrap items-center gap-3 text-[10.5px] text-bone/45">
        <span className="flex items-center gap-1"><Thermometer size={11} /> {t('tempLbl')} {t('vsNormal')}</span>
        <span className="flex items-center gap-1"><i className="h-2 w-2 rounded-sm bg-white/15" /><i className="h-2 w-2 rounded-sm bg-sky" /> {t('rainLbl')}: {t('normalYear')} / {t('fcLbl')}</span>
        <span className="flex items-center gap-1"><i className="h-1.5 w-1.5 rounded-full bg-leaf" /> {t('inField')}</span>
      </div>
      {sig.length > 0 && (
        <div className="mt-3 flex flex-col gap-1.5">
          {sig.filter((s) => !(s === 'warmer' && sig.includes('heat_grainfill'))).map((s) => (
            <div key={s} className={`flex items-start gap-2 rounded-xl border p-2.5 text-[13px] leading-snug ${s === 'heat_grainfill' || s === 'drier' ? 'border-ember/30 bg-ember/[0.07] text-ember' : 'border-sky/25 bg-sky/[0.06] text-sky'}`}>
              {s === 'wetter' || s === 'drier' ? <CloudRain size={15} className="mt-0.5 shrink-0" /> : <Thermometer size={15} className="mt-0.5 shrink-0" />}
              <span>{t(`sig_${s}`)}</span>
            </div>
          ))}
        </div>
      )}
      {f?.effect && (
        <div className="mt-3 rounded-xl border border-white/[0.07] bg-ink-900/60 p-3 text-[12.5px]">
          <div className="flex items-center justify-between gap-3">
            <span className="text-bone/65">{t('fcYieldEffect')}</span>
            <span className={`num text-[15px] ${Math.abs(f.effect.pct) < 0.01 ? 'text-bone' : f.effect.pct > 0 ? 'text-leaf' : 'text-ember'}`}>
              {f.effect.pct > 0 ? '+' : ''}{(f.effect.pct * 100).toFixed(1)}%</span>
          </div>
          <div className="num mt-1.5 flex flex-wrap gap-x-3 gap-y-1 text-[11px] text-bone/50">
            <span>{t('tempLbl')} {f.effect.dT_win > 0 ? '+' : ''}{f.effect.dT_win}°C</span>
            <span>{t('lastMonths')} {f.effect.dT_late > 0 ? '+' : ''}{f.effect.dT_late}°C</span>
            <span>{t('rainLbl')} {f.effect.dP_win > 0 ? '+' : ''}{Math.round(f.effect.dP_win * 100)}%</span>
            {Math.abs(f.effect.hot35_win) >= 0.5 && <span>{f.effect.hot35_win > 0 ? '+' : ''}{f.effect.hot35_win} {t('hotDays')}</span>}
            {Math.abs(f.effect.frost_win) >= 0.5 && <span>{f.effect.frost_win > 0 ? '+' : ''}{f.effect.frost_win} {t('frostNights')}</span>}
          </div>
          <div className="mt-1.5 text-[10.5px] leading-relaxed text-bone/40">
            {f.effect.calibration === 0 ? t('fcZero') : `${t('fcHonest')} ${Math.round(f.effect.calibration * 100)}%.`}
          </div>
        </div>
      )}
      {f && f.covered?.length > 0 ? (
        <div className="mt-3 flex items-center justify-between gap-3 rounded-xl border border-white/[0.07] bg-ink-900/60 p-3 text-[12.5px]">
          <span className="text-bone/65"><Droplets size={13} className="mr-1 inline text-sky" />{t('irrigationVsNormal')}</span>
          <span className="num text-bone">{crop.water.irrigation_mm} mm <span className="text-bone/40">· {t('normalYear')} {f.irrigation_mm_normal} mm</span></span>
        </div>
      ) : (
        <p className="mt-3 text-[12.5px] leading-relaxed text-bone/55">{t('beyondForecast')}</p>
      )}
      <p className="mt-2 text-[10.5px] leading-relaxed text-bone/35">{f?.covered?.length ? `${t('forecastUsed')} ` : ''}{outlook.model}.</p>
    </div>
  )
}

/* ---------------------------------------------------------------- water-saving methods with field totals */
export function WaterSavingCard({ crop, acres, limit }) {
  const { t, lang } = useLang()
  const a = acres || 1
  const list = (crop.water_saving || []).slice(0, limit || 99)
  const fieldLakhL = (crop.water.irrigation_mm * 4.047 * a) / 100 // m³ -> lakh litres
  if (!list.length) return <p className="text-[13px] text-bone/55">{t('noIrrigation')}</p>
  return (
    <div>
      {crop.water.irrigation_mm > 0 ? (
        <div className="mb-3 flex items-baseline gap-2 text-[13.5px] text-bone/70">
          {t('waterBill')} <span className="num text-[22px] text-sky">{fmt(fieldLakhL, 1)}</span> {t('lakhLitres')}
        </div>
      ) : <p className="mb-3 text-[12.5px] text-bone/55">{t('noIrrigation')}</p>}
      <div className="space-y-2">
        {list.map((m, i) => {
          const savedL = m.m3_acre ? m.m3_acre.map((v) => (v * a) / 100) : null
          const hours = m.motor_hours_acre ? m.motor_hours_acre.map((v) => v * a) : null
          const range = (xs, d) => (xs[0] === xs[1] ? fmt(xs[0], d) : `${fmt(xs[0], d)}–${fmt(xs[1], d)}`)
          return (
            <motion.div key={m.id} initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: i * 0.05 }}
              className={`rounded-2xl border p-3.5 ${m.suitable ? 'border-white/[0.07] bg-ink-900/60' : 'border-white/[0.04] bg-ink-900/30 opacity-60'}`}>
              <div className="flex items-start justify-between gap-3">
                <div className="text-[15px] leading-snug text-bone">{L(m.name, lang)}</div>
                {m.pct ? (
                  <span className="num shrink-0 rounded-full bg-sky/15 px-2.5 py-1 text-[13px] text-sky">
                    −{m.pct[0] === m.pct[1] ? Math.round(m.pct[0] * 100) : `${Math.round(m.pct[0] * 100)}–${Math.round(m.pct[1] * 100)}`}%
                  </span>
                ) : <span className="shrink-0 rounded-full bg-white/[0.06] px-2.5 py-1 text-[11px] text-bone/55"><Droplets size={11} className="mr-1 inline" />✓</span>}
              </div>
              <p className="mt-1.5 text-[12.5px] leading-relaxed text-bone/60">{L(m.how, lang)}</p>
              <div className="mt-2 flex flex-wrap items-center gap-1.5 text-[11.5px]">
                {savedL ? (
                  <>
                    <span className="chip border-sky/30 text-sky"><Droplets size={11} /> {t('saves')} {range(savedL, 1)} {t('lakhL')}</span>
                    <span className="chip"><Zap size={11} /> {range(hours, 0)} {t('motorHours')}</span>
                  </>
                ) : <span className="text-bone/45">{t('savesWater')}</span>}
                <span className={`chip ${m.cost === 'low' ? 'border-leaf/30 text-leaf' : m.cost === 'high' ? 'border-wheat/30 text-wheat' : ''}`}>{t(`cost_${m.cost}`)}</span>
                {!m.suitable && <span className="chip border-ember/30 text-ember">{t('notLightSoil')}</span>}
              </div>
              <div className="num mt-1.5 text-[10px] text-bone/35">{m.ref.replace('PAU-R', 'PAU Rabi 2025-26').replace('PAU-K', 'PAU Kharif 2026')}</div>
            </motion.div>
          )
        })}
      </div>
      <p className="mt-2 text-[10.5px] leading-relaxed text-bone/35">{t('overlapNote')} Energy: 30 m head, 45% pump efficiency.</p>
    </div>
  )
}
