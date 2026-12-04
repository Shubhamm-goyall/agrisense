import { motion } from 'framer-motion'
import { ArrowRight, CalendarClock, CalendarDays, Hourglass, Loader2, Sprout, Wheat } from 'lucide-react'
import { useEffect, useState } from 'react'
import { fmt } from '../lib/agro.js'
import { inr, shortDate, useLang } from '../lib/i18n.jsx'
import CropIcon from './CropIcon.jsx'

const TONE = {
  open: 'border-leaf/40 bg-leaf/[0.08] text-leaf',
  late: 'border-wheat/40 bg-wheat/[0.08] text-wheat',
  very_late: 'border-ember/40 bg-ember/[0.08] text-ember',
  upcoming: 'border-sky/35 bg-sky/[0.07] text-sky',
  missed: 'border-white/15 bg-white/[0.03] text-bone/55',
}

/** One-line, date-aware sowing status for a crop (chip). */
export function SowChip({ sowing }) {
  const { t, lang } = useLang()
  if (!sowing) return null
  const s = sowing
  const label = s.status === 'upcoming' ? `${t('sowFrom')} ${shortDate(s.date, lang)}`
    : s.status === 'missed' ? `${t('sowNext')} ${shortDate(s.date, lang, true)}`
      : `${t(`sow_${s.status}`)} · ${s.days_left} ${t('daysLeft')}`
  return <span className={`chip ${TONE[s.status]}`}>{label}</span>
}

/** The big "when do I sow" block for the recommended crop, relative to today. */
export function SowNow({ crop }) {
  const { t, lang } = useLang()
  const s = crop.sowing
  if (!s) return null
  const Icon = s.status === 'upcoming' ? CalendarClock : s.status === 'missed' ? Hourglass : Sprout
  return (
    <div className={`rounded-2xl border p-4 ${TONE[s.status]}`}>
      <div className="flex items-start gap-3">
        <Icon size={24} className="mt-0.5 shrink-0" />
        <div className="min-w-0 flex-1">
          <div className="text-[12.5px] opacity-80">{t('todayIs')} {shortDate(new Date(), lang, true)}</div>
          <div className="mt-0.5 text-[19px] font-medium leading-snug text-bone">
            {s.status === 'open' && <>{t('sow_open')} — {t('until')} {shortDate(s.deadline, lang)}</>}
            {s.status === 'late' && <>{t('sow_late')} — {t('until')} {shortDate(s.deadline, lang)}</>}
            {s.status === 'very_late' && <>{t('sow_very_late')} — {t('until')} {shortDate(s.deadline, lang)}</>}
            {s.status === 'upcoming' && <>{t('sowFrom')} {shortDate(s.date, lang)} – {shortDate(s.end, lang)}</>}
            {s.status === 'missed' && <>{t('sowMissed')} {shortDate(s.date, lang, true)}</>}
          </div>
          {s.days_left != null && <div className="num mt-1 text-[13px]">{s.days_left} {t('daysLeft')}</div>}
          {s.status === 'upcoming' && <div className="num mt-1 text-[13px]">{s.days_to_start} {t('daysToGo')}</div>}
          {s.varieties && <div className="mt-2 text-[13.5px] text-bone/80">{t('useVarieties')}: <b className="font-medium text-bone">{s.varieties}</b></div>}
          {s.penalty_q_acre > 0 && (
            <div className="mt-1.5 text-[13px] text-bone/75">≈ <span className="num">{fmt(s.penalty_q_acre, 1)}</span> {t('lessYield')}</div>
          )}
          {s.note && <div className="mt-1 text-[12px] text-bone/55">{s.note}</div>}
          {s.ref && <div className="num mt-2 text-[10px] text-bone/35 sm:hidden">Source: {s.ref.replace('PAU-R', 'PAU Rabi').replace('PAU-K', 'PAU Kharif')}</div>}
        </div>
        {s.ref && <span className="num hidden shrink-0 text-[10px] text-bone/35 sm:inline">{s.ref.replace('PAU-R', 'PAU R').replace('PAU-K', 'PAU K')}</span>}
      </div>
    </div>
  )
}

/** Dated 12-month rotation for this field, from today. */
export function useYearPlan(field, place, season, irrigation, objective) {
  const [data, setData] = useState(null)
  useEffect(() => {
    if (!field) return
    let live = true
    setData(null)
    fetch('/api/yearplan', {
      method: 'POST', headers: { 'content-type': 'application/json' },
      body: JSON.stringify({ lat: field.centroid[1], lon: field.centroid[0], place, season, irrigation, objective }),
    }).then((r) => r.json()).then((d) => live && setData(d)).catch(() => live && setData({ slots: [] }))
    return () => { live = false }
  }, [field, season, irrigation, objective]) // eslint-disable-line react-hooks/exhaustive-deps
  return data
}

export function YearPlan({ plan, acres }) {
  const { t, lang, cropName } = useLang()
  if (!plan) return <div className="flex items-center gap-2 text-[13px] text-bone/55"><Loader2 size={15} className="animate-spin text-leaf" /> {t('planning')}</div>
  const a = acres || 1
  return (
    <div>
      <div className="flex items-center gap-2 text-[13px] text-bone/60"><CalendarDays size={15} className="text-leaf" /> {t('todayIs')} {shortDate(plan.today || new Date(), lang, true)}</div>
      <ol className="mt-3 space-y-2">
        {plan.slots.map((sl, i) => (
          <motion.li key={i} initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: i * 0.08 }}>
            {sl.empty ? (
              <div className="rounded-2xl border border-dashed border-white/10 p-3.5 text-[13px] text-bone/50">
                <b className="text-bone/70">{t(sl.season)}</b> · {t('nothingFits')}
              </div>
            ) : (
              <div className="rounded-2xl border border-white/[0.08] bg-ink-900/60 p-3.5">
                <div className="flex items-center gap-3">
                  <span className="flex w-10 justify-center"><CropIcon crop={sl.crop} size={30} /></span>
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-baseline gap-x-2">
                      <span className="text-[17px] text-bone">{cropName(sl.crop)}</span>
                      <span className="text-[12px] text-bone/45">{t(sl.season)}</span>
                    </div>
                    <div className="num mt-0.5 flex flex-wrap items-center gap-1.5 text-[12.5px] text-bone/65">
                      <Sprout size={12} className="text-leaf" /> {shortDate(sl.sowing.date, lang)}
                      <ArrowRight size={11} className="text-bone/35" />
                      <Wheat size={12} className="text-wheat" /> {shortDate(sl.harvest, lang)}
                    </div>
                  </div>
                  <div className="text-right">
                    <div className="num text-[14px] text-bone">{fmt(sl.yield_lo_q_acre * a, 0)}–{fmt(sl.yield_hi_q_acre * a, 0)} q</div>
                    {sl.profit_acre != null && <div className="num text-[12px] text-wheat">{inr(sl.profit_acre * a)}</div>}
                  </div>
                </div>
                <div className="mt-2 flex flex-wrap gap-1.5"><SowChip sowing={sl.sowing} />
                  {sl.sowing.varieties && sl.sowing.status !== 'open' && <span className="chip">{sl.sowing.varieties}</span>}
                  {sl.sowing.note && <span className="chip">{sl.sowing.note}</span>}
                </div>
              </div>
            )}
          </motion.li>
        ))}
      </ol>
      <p className="mt-2 text-[10.5px] leading-relaxed text-bone/35">{t('yearPlanNote')}</p>
    </div>
  )
}
