import { AnimatePresence, LayoutGroup, motion } from 'framer-motion'
import {
  BookOpen, CalendarDays, FlaskConical, ChevronDown, CloudRain, Coins, Droplets, Eye, EyeOff, Layers, MapPin, Plus, Satellite, Sprout,
  Sun, Thermometer, TriangleAlert, Volume2, VolumeX, Wheat, Wind,
} from 'lucide-react'
import { useEffect, useMemo, useRef, useState } from 'react'
import { fmt, pct, SEASONS } from '../lib/agro.js'
import { inr, shortDate, speak, useLang } from '../lib/i18n.jsx'
import { ClimateChart, NdviSpark, Ring } from './charts.jsx'
import CropIcon from './CropIcon.jsx'
import { SoilTestsDetailed, SoilTestsSimple } from './SoilTests.jsx'
import { SHC_TEXT } from '../lib/shc.js'
import { createPortal } from 'react-dom'
import { useAuth } from '../lib/auth.jsx'
import { AlertsBanner, MandiCard, MandiLine, PrintReport, SeasonCalendar, ShareBar, WhyBars, WhyChips, useAlerts, useMandi } from './Extras.jsx'
import { BookmarkPlus, Check } from 'lucide-react'
import { Segmented } from './Toolbar.jsx'
import { OutlookCard, WaterSavingCard, YieldCard } from './Outlook.jsx'
import { SowChip, SowNow, YearPlan, useYearPlan } from './Sowing.jsx'
import Diversify, { useAlternatives } from './Diversify.jsx'
import { MessageCircleQuestion, Shuffle } from 'lucide-react'
import { useNavigate } from 'react-router-dom'
import { CloudSun } from 'lucide-react'

const ease = [0.2, 0.7, 0.2, 1]
const card = {
  hidden: { opacity: 0, y: 24 },
  show: (i = 0) => ({ opacity: 1, y: 0, transition: { delay: 0.2 + i * 0.07, duration: 0.65, ease } }),
}

function Section({ i, icon: Icon, kicker, title, right, children }) {
  return (
    <motion.section custom={i} variants={card} initial="hidden" animate="show" className="rounded-2xl border border-white/[0.07] bg-white/[0.025] p-4 sm:p-5">
      <div className="mb-4 flex items-start justify-between gap-3">
        <div>
          <div className="kicker flex items-center gap-2">{Icon && <Icon size={12} className="text-leaf" />}{kicker}</div>
          {title && <h3 className="mt-1.5 text-[17px] font-medium tracking-tight text-bone">{title}</h3>}
        </div>
        {right}
      </div>
      {children}
    </motion.section>
  )
}

function CropOrb({ crop, size = 128 }) {
  return (
    <div className="relative shrink-0" style={{ width: size, height: size }}>
      <motion.div className="absolute inset-0 rounded-full" style={{ background: `radial-gradient(circle at 35% 30%, ${crop.color}, ${crop.color}22 60%, transparent 72%)`, filter: 'blur(2px)' }}
        animate={{ scale: [1, 1.05, 1] }} transition={{ duration: 4, repeat: Infinity, ease: 'easeInOut' }} />
      <svg viewBox="0 0 100 100" className="absolute inset-0 animate-[spin_24s_linear_infinite]">
        <circle cx="50" cy="50" r="47" fill="none" stroke={crop.color} strokeOpacity=".45" strokeDasharray="1 5" />
      </svg>
      <div className="absolute inset-0 flex items-center justify-center">
        <motion.span key={crop.id} initial={{ scale: 0.4, rotate: -20, opacity: 0 }} animate={{ scale: 1, rotate: 0, opacity: 1 }} transition={{ type: 'spring', stiffness: 180, damping: 14 }}>
          <CropIcon crop={crop} size={size * 0.44} />
        </motion.span>
      </div>
    </div>
  )
}

const qRange = (c) => `${fmt(c.yield_lo * 10 / 2.471, 0)}–${fmt(c.yield_hi * 10 / 2.471, 0)}`

function ndviKey(v) {
  if (v < 0.15) return 'ndviBare'
  if (v < 0.3) return 'ndviYoung'
  if (v < 0.55) return 'ndviGrowing'
  return 'ndviDense'
}

/* ---------------------------------------------------------------- SIMPLE (farmer) VIEW */
function BigTile({ icon: Icon, label, value, unit, tone = 'leaf' }) {
  const color = { leaf: 'text-leaf', wheat: 'text-wheat', sky: 'text-sky' }[tone]
  return (
    <div className="min-w-0 rounded-2xl border border-white/[0.08] bg-ink-900/70 p-3 sm:p-4">
      <Icon size={22} className={color} />
      <div className="mt-2 text-[12px] leading-tight text-bone/55 sm:text-[12.5px]">{label}</div>
      <div className="num mt-1 whitespace-nowrap text-[clamp(15px,4.6vw,26px)] leading-none tracking-tight text-bone">{value}</div>
      <div className="mt-1 text-[12px] text-bone/50">{unit}</div>
    </div>
  )
}

/** 4-5 crops side by side: the best match is pre-selected; tapping one switches the whole advice to it. */
function CropPicker({ items, pick, onPick, bestId }) {
  const { t, lang, cropName } = useLang()
  return (
    <div>
      <div className="mb-2 flex flex-wrap items-baseline justify-between gap-x-3 gap-y-0.5 px-1">
        <span className="kicker">{t('pickCrop')}</span>
        <span className="text-[11px] text-bone/40">{t('tapToSee')}</span>
      </div>
      <div className="no-scrollbar -mx-3 flex snap-x snap-mandatory scroll-px-3 gap-2 overflow-x-auto px-3 pb-1 pt-2.5 sm:-mx-1 sm:scroll-px-1 sm:px-1">
        {items.map((c) => {
          const sel = c.id === pick
          const sp = c.sowing || {}
          const now = ['open', 'late', 'very_late'].includes(sp.status)
          return (
            <button key={c.id} onClick={() => onPick(c.id)} aria-pressed={sel}
              className={`relative flex w-[150px] shrink-0 snap-start flex-col rounded-2xl border p-3 text-left transition ${sel ? 'border-leaf bg-leaf/[0.1] ring-1 ring-leaf/40' : 'border-white/[0.08] bg-ink-900/60 hover:border-white/25'} ${sp.status === 'missed' && !sel ? 'opacity-70' : ''}`}>
              {c.id === bestId && <span className="absolute -top-2 left-2 rounded-full bg-leaf px-2 py-0.5 text-[10px] font-semibold text-ink-950">{t('bestMatch')}</span>}
              <div className="mt-1 flex min-h-[38px] items-center gap-2">
                <CropIcon crop={c} size={26} />
                <span className="line-clamp-2 text-[14px] leading-tight text-bone">{cropName(c)}</span>
              </div>
              <div className="num mt-2 text-[15px] text-wheat">{c.econ ? inr(c.econ.profit_acre) : '—'}</div>
              <div className="text-[10.5px] text-bone/45">{c.econ ? `${t('perAcre')} · ${Math.round(c.months)} ${t('monthsShort')}` : t('noMsp')}</div>
              <div className="num mt-1.5 flex items-center gap-1 whitespace-nowrap text-[11.5px] text-bone/65"><Droplets size={11} className="text-sky" /> {c.water.irrigations} {t(c.water.irrigations === 1 ? 'irrigation1' : 'irrigations')}</div>
              <div className={`mt-auto truncate pt-1.5 text-[11px] ${now ? 'text-leaf' : sp.status === 'missed' ? 'text-bone/45' : 'text-sky'}`}>
                {now ? t('sow_open') : sp.status === 'missed' ? `${t('sowNext')} ${shortDate(sp.date, lang, true)}` : `${t('sowFrom')} ${shortDate(sp.date, lang)}`}</div>
            </button>
          )
        })}
      </div>
    </div>
  )
}

/* Questions come after sowing: save the field with its sowing date, then ask in the crop diary's chat. */
function DiaryHint() {
  const { t } = useLang()
  return (
    <div className="flex gap-3 rounded-2xl border border-leaf/20 bg-leaf/[0.05] p-4">
      <MessageCircleQuestion size={20} className="mt-0.5 shrink-0 text-leaf" />
      <div>
        <div className="text-[15px] text-bone">{t('askAfterSowing')}</div>
        <p className="mt-1 text-[13px] leading-relaxed text-bone/60">{t('askAfterSowingHow')}</p>
      </div>
    </div>
  )
}

function SimpleView({ rec, events, season, alerts, mandi, onPrint, script, acres, yearPlan, alts, crop, pick, onPick, choices, onSaveSowing }) {
  const { t, lang, cropName } = useLang()
  const [talking, setTalking] = useState(false)
  const top = crop
  const best = rec.ranked[0]
  const sat = events.satellite?.data
  const ic = top.intercrops?.[0]
  useEffect(() => { window.speechSynthesis?.cancel(); setTalking(false) }, [top.id])

  useEffect(() => () => window.speechSynthesis?.cancel(), [])

  return (
    <>
      {choices.length > 1 && <CropPicker items={choices} pick={pick} onPick={onPick} bestId={best.id} />}
      <motion.section key={top.id} variants={card} initial="hidden" animate="show" className="relative overflow-hidden rounded-3xl border border-white/10 p-4 sm:p-6"
        style={{ background: `radial-gradient(120% 90% at 0% 0%, ${top.color}2e, transparent 60%), rgba(255,255,255,.03)` }}>
        <div className="text-[14px] text-bone/65">
          {top.id === best.id ? `${t('bestFor')} ${t(season)} ${t('season')}` : <>{t('yourPick')} · <button onClick={() => onPick(best.id)} className="underline decoration-leaf/50 underline-offset-2 hover:text-bone">{t('bestMatch')}: {cropName(best)}</button></>}
        </div>
        <div className="mt-3 flex items-center gap-4 sm:gap-5">
          <div className="sm:hidden"><CropOrb crop={top} size={76} /></div>
          <div className="hidden sm:block"><CropOrb crop={top} size={118} /></div>
          <div className="min-w-0">
            <AnimatePresence mode="wait">
              <motion.h2 key={top.id + lang} initial={{ opacity: 0, y: 14, filter: 'blur(6px)' }} animate={{ opacity: 1, y: 0, filter: 'blur(0px)' }}
                className={`${lang === 'en' ? 'display' : 'font-semibold'} text-[clamp(38px,4.4vw,58px)] leading-none`}>{cropName(top)}</motion.h2>
            </AnimatePresence>
            {lang !== 'en' && <div className="mt-2 text-[14px] text-bone/50">{top.name}</div>}
            <div className="hidden sm:block">
              <div className="mt-3 flex flex-wrap gap-1.5">
                {top.p_local > 0.5 && <span className="chip border-leaf/30 text-leaf">{t('commonHere')}</span>}
                {top.p_land > 0.5 && <span className="chip">{t('suitsLand')}</span>}
              </div>
              <WhyChips crop={top} />
            </div>
          </div>
        </div>
        <div className="sm:hidden">
          <div className="mt-3 flex flex-wrap gap-1.5">
            {top.p_local > 0.5 && <span className="chip border-leaf/30 text-leaf">{t('commonHere')}</span>}
            {top.p_land > 0.5 && <span className="chip">{t('suitsLand')}</span>}
          </div>
          <WhyChips crop={top} />
        </div>

        <div className="mt-5 grid grid-cols-3 gap-1.5 sm:mt-6 sm:gap-2">
          <BigTile icon={Wheat} label={t('expectedYield')} value={qRange(top)} unit={t('qPerAcre')} />
          <BigTile icon={Coins} tone="wheat" label={t('profitAcre')} value={top.econ ? inr(top.econ.profit_acre) : '—'} unit={top.econ ? t('perAcre') : t('noMsp')} />
          <BigTile icon={Droplets} tone="sky" label={t('waterNeed')} value={top.water.irrigations} unit={t(top.water.irrigations === 1 ? 'irrigation1' : 'irrigations')} />
        </div>

        <div className="mt-3"><SowNow crop={top} /></div>
        {sat?.available && sat.latest.ndvi >= 0.15 && (
          <div className="mt-2 flex items-start gap-2 rounded-xl border border-white/[0.08] bg-ink-900/60 p-3 text-[13px] text-bone/70">
            <Satellite size={15} className="mt-0.5 shrink-0 text-leaf" />
            <span>{t('satSown')} ({shortDate(sat.latest.date, lang)})</span>
          </div>
        )}

        <div className="mt-3"><YieldCard crop={top} acres={acres} compact /></div>

        <button
          onClick={() => {
            if (talking) { window.speechSynthesis.cancel(); setTalking(false); return }
            if (speak(script, lang, () => setTalking(false))) setTalking(true)
          }}
          className="btn-primary mt-4 w-full justify-center py-4 text-[17px]"
        >
          {talking ? <VolumeX size={20} /> : <Volume2 size={20} />} {talking ? t('stop') : t('listen')}
        </button>
        <div className="mt-2"><ShareBar text={script} onPrint={onPrint} /></div>
      </motion.section>

      <AlertsBanner alerts={alerts} />
      {mandi[top.id] && <MandiLine price={mandi[top.id]} msp={top.econ?.msp} />}

      {rec.outlook?.months?.length > 0 && (
        <Section i={1} icon={CloudSun} kicker={t('outlook')} title={t('outlookTitle')}>
          <OutlookCard outlook={rec.outlook} crop={top} />
        </Section>
      )}

      <Section i={1} icon={Droplets} kicker={t('saveWater')}>
        <WaterSavingCard crop={top} acres={acres} limit={3} />
      </Section>

      <Section i={1} icon={CalendarDays} kicker={t('calendar')}>
        <SeasonCalendar crop={top} compact onSaveSowing={(d) => onSaveSowing(top.id, d)} />
      </Section>

      <DiaryHint />

      <Section i={1} icon={CalendarDays} kicker={t('yearPlanKicker')} title={t('yearPlan')}>
        <YearPlan plan={yearPlan} acres={acres} />
      </Section>

      {sat?.available && (
        <motion.section custom={1} variants={card} initial="hidden" animate="show" className="flex items-center gap-4 rounded-2xl border border-white/[0.07] bg-white/[0.025] p-4">
          <div className="relative h-12 w-12 shrink-0 overflow-hidden rounded-xl border border-white/10" style={{ background: sat.latest.ndvi > 0.3 ? '#58b446' : sat.latest.ndvi > 0.15 ? '#dec466' : '#b0804a' }}>
            <Satellite size={18} className="absolute inset-0 m-auto text-ink-950/70" />
          </div>
          <div>
            <div className="text-[12px] text-bone/50">{t('fieldNow')}</div>
            <div className="text-[16px] text-bone">{t(ndviKey(sat.latest.ndvi))}</div>
            <div className="num text-[11px] text-bone/40">{t('seen')} {shortDate(sat.latest.date, lang)}</div>
          </div>
        </motion.section>
      )}

      {events.shc?.data && (
        <Section i={2} icon={FlaskConical} kicker={SHC_TEXT.title[lang] || SHC_TEXT.title.en}>
          <SoilTestsSimple shc={events.shc.data} />
        </Section>
      )}

      <Section i={3} icon={Shuffle} kicker={t('altKicker')} title={t('altTitle')}>
        <Diversify data={alts} acres={acres} />
      </Section>

      {ic && (
        <Section i={3} icon={Plus} kicker={t('sowTogether')}>
          <div className="text-[18px] text-bone">{lang === 'pa' ? ic.pa : lang === 'hi' ? ic.hi : ic.en}</div>
          <RowPattern ic={ic} />
          <p className="mt-3 text-[13.5px] leading-relaxed text-bone/70">{ic.benefit}</p>
          <p className="num mt-2 text-[10.5px] text-bone/35">Source: PAU Package of Practices · {ic.ref.replace('PAU-R', 'Rabi 2025-26').replace('PAU-K', 'Kharif 2026')}</p>
        </Section>
      )}
    </>
  )
}

/* visual of the row pattern for an intercrop, e.g. 1 cane : 1 moong */
function RowPattern({ ic }) {
  const [a, b] = ic.rows || [1, 1]
  const unit = [...Array(Math.min(a, 6)).fill('main'), ...Array(Math.min(b, 3)).fill('with')]
  const rows = [...unit, ...unit, ...unit].slice(0, 18)
  return (
    <div className="mt-4 flex h-16 items-end gap-[5px] rounded-xl border border-white/[0.06] bg-ink-950/60 px-3 pb-2">
      {rows.map((r, i) => (
        <motion.div key={i} initial={{ height: 0 }} animate={{ height: r === 'main' ? 44 : 26 }} transition={{ delay: i * 0.03, duration: 0.5 }}
          className="flex-1 rounded-t-full" style={{ background: r === 'main' ? 'linear-gradient(#c8f169,#6f9a1f)' : 'linear-gradient(#f3c969,#b5891f)' }} />
      ))}
    </div>
  )
}

/* ---------------------------------------------------------------- DETAILED VIEW */
const COMP = [['suit', 'Suitability', '#c8f169'], ['profit', 'Profit', '#f3c969'], ['water', 'Water saving', '#7dd3fc'], ['cost', 'Low cost', '#c084fc']]

function Ranking({ rec, selected, onSelect }) {
  const { cropName } = useLang()
  const max = Math.max(...rec.ranked.map((c) => c.score))
  return (
    <LayoutGroup>
      <ul className="space-y-1.5">
        {rec.ranked.map((c, i) => (
          <motion.li key={c.id} layout transition={{ type: 'spring', stiffness: 380, damping: 34 }}>
            <button onClick={() => onSelect(c.id)}
              className={`flex w-full items-center gap-3 rounded-xl px-3 py-2.5 text-left transition ${selected === c.id ? 'bg-white/[0.07] ring-1 ring-leaf/30' : 'hover:bg-white/[0.04]'}`}>
              <span className="num w-4 text-[11px] text-bone/35">{i + 1}</span>
              <span className="flex w-7 justify-center"><CropIcon crop={c} size={22} /></span>
              <div className="min-w-0 flex-1">
                <div className="flex items-center justify-between text-[13.5px]">
                  <span className="truncate">{c.name} <span className="text-bone/35">· {cropName(c) !== c.name ? cropName(c) : ''}</span></span>
                  <span className="num text-[12px] text-bone/70">{(c.score * 100).toFixed(0)}</span>
                </div>
                <div className="mt-1.5 flex h-1.5 overflow-hidden rounded-full bg-white/[0.06]" style={{ width: `${Math.max(6, (c.score / max) * 100)}%` }}>
                  {COMP.map(([k, , col]) => rec.weights[k] > 0 && (
                    <motion.div key={k} style={{ background: col }} initial={{ flexGrow: 0 }} animate={{ flexGrow: rec.weights[k] * c.components[k] + 0.0001 }} transition={{ duration: 0.8, ease }} />
                  ))}
                </div>
                {c.sowing?.status !== 'open' && <div className="mt-1.5 text-[11px]"><SowChip sowing={c.sowing} /></div>}
              </div>
            </button>
          </motion.li>
        ))}
      </ul>
      <div className="mt-3 flex flex-wrap gap-3 px-1 text-[10.5px] text-bone/45">
        {COMP.map(([k, l, col]) => rec.weights[k] > 0 && <span key={k} className="flex items-center gap-1.5"><i className="h-2 w-2 rounded-sm" style={{ background: col }} />{l} ×{rec.weights[k]}</span>)}
      </div>
      {rec.ranked.some((c) => c.sowing?.status === 'missed') && (
        <p className="mt-2 px-1 text-[10.5px] leading-snug text-bone/40">Crops that can still be sown this season come first, then the rest by score.</p>
      )}
    </LayoutGroup>
  )
}

function Stat({ label, value, sub }) {
  return (
    <div className="rounded-xl border border-white/[0.07] bg-ink-900/60 px-3 py-2.5">
      <div className="text-[10.5px] text-bone/45">{label}</div>
      <div className="num mt-0.5 text-[17px]">{value}</div>
      {sub && <div className="num text-[10px] text-bone/40">{sub}</div>}
    </div>
  )
}

function CropDetail({ crop }) {
  const e = crop.econ
  const w = crop.water
  return (
    <div className="space-y-5">
      <div className="flex items-center gap-5">
        <Ring value={crop.p_land} size={82} stroke={7}><span className="num text-[16px]">{pct(crop.p_land)}</span></Ring>
        <Ring value={crop.p_local} size={82} stroke={7} color="#f3c969"><span className="num text-[16px]">{pct(crop.p_local)}</span></Ring>
        <div className="text-[12px] leading-relaxed text-bone/60">
          <div><b className="text-leaf">Land suitability</b> — agro-climate model: how often districts with this climate, soil and irrigation grow it.</div>
          <div className="mt-1"><b className="text-wheat">Local practice</b> — same model plus how common it is in your state.</div>
        </div>
      </div>
      <div>
        <div className="kicker mb-2">Yield · 80% range from held-out districts</div>
        <div className="grid grid-cols-3 gap-2">
          <Stat label="Low" value={`${fmt(crop.yield_lo * 10 / 2.471, 1)} q`} sub="per acre" />
          <Stat label="Expected" value={`${fmt(crop.yield_q_acre, 1)} q`} sub={`${fmt(crop.yield_t_ha, 2)} t/ha`} />
          <Stat label="High" value={`${fmt(crop.yield_hi * 10 / 2.471, 1)} q`} sub="per acre" />
        </div>
      </div>
      <div>
        <div className="kicker mb-2">Economics per acre · at MSP</div>
        {e ? (
          <div className="grid grid-cols-3 gap-2">
            <Stat label="MSP" value={inr(e.msp)} sub={`/q · ${e.msp_ref}`} />
            <Stat label="Cost (A2+FL)" value={inr(e.cost_acre)} sub={`${inr(e.cost_per_q)}/q`} />
            <Stat label="Gross return" value={inr(e.gross_acre)} />
            <Stat label="Profit" value={inr(e.profit_acre)} sub={`${inr(e.profit_lo_acre)} – ${inr(e.profit_hi_acre)}`} />
            <Stat label="Break-even" value={`${e.breakeven_q_acre} q`} sub="per acre" />
          </div>
        ) : <p className="text-[12.5px] text-bone/55">No Minimum Support Price for this crop — returns depend on the local mandi rate.</p>}
      </div>
      <div>
        <div className="kicker mb-2">Water · FAO-56 crop coefficients × your field's ET₀</div>
        <div className="grid grid-cols-4 gap-2">
          <Stat label="Crop needs" value={`${w.etc_mm} mm`} sub={`${w.days} days`} />
          <Stat label="Rain gives" value={`${w.eff_rain_mm} mm`} sub="effective" />
          <Stat label="Irrigate" value={`${w.irrigation_mm} mm`} sub={`≈ ${w.irrigations} × 75 mm`} />
          <Stat label="Per acre" value={`${(w.m3_per_acre / 1000).toFixed(1)}k m³`} />
        </div>
      </div>
      <div className="flex items-center gap-2 text-[12.5px] text-bone/65"><CalendarDays size={14} className="text-leaf" /> Sow {crop.sow} {crop.sow_ref && <span className="num text-[10.5px] text-bone/35">({crop.sow_ref})</span>}</div>
      {crop.intercrops?.length > 0 && (
        <div>
          <div className="kicker mb-2">PAU-recommended intercrops</div>
          <div className="space-y-2">
            {crop.intercrops.map((ic) => (
              <div key={ic.en} className="rounded-xl border border-white/[0.07] bg-ink-900/60 p-3.5">
                <div className="text-[14px] text-bone">{ic.en}</div>
                <RowPattern ic={ic} />
                <div className="mt-2 grid gap-1 text-[12px] text-bone/60">
                  <div><b className="text-bone/80">Layout</b> · {ic.layout}</div>
                  <div><b className="text-bone/80">Seed</b> · {ic.seed}</div>
                  <div><b className="text-bone/80">When</b> · {ic.when}</div>
                  <div className="text-leaf/85">{ic.benefit}</div>
                </div>
                <div className="num mt-1.5 text-[10px] text-bone/35">{ic.ref}</div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  )
}

function SatelliteCard({ sat, loading, onOverlay }) {
  const { t } = useLang()
  const [on, setOn] = useState(true)
  if (loading) return (
    <div className="flex items-center gap-3 text-[13px] text-bone/55">
      <span className="h-4 w-4 shrink-0 animate-spin rounded-full border-2 border-leaf/25 border-t-leaf" />{t('satLoading')}
    </div>
  )
  if (!sat?.available) return <p className="text-[13px] text-bone/55">{sat?.reason || 'Satellite imagery unavailable for this field right now.'}</p>
  return (
    <>
      <div className="flex items-end justify-between">
        <div>
          <div className="num text-[44px] leading-none">{sat.latest.ndvi.toFixed(2)}</div>
          <div className="mt-1 text-[12px] text-bone/45">mean NDVI · {sat.latest.pixels} pixels @ 10 m</div>
        </div>
        <div className="text-right">
          <div className="text-[15px] text-leaf">{sat.status.label}</div>
          <div className="num text-[11px] text-bone/45">{sat.latest.date} · {sat.latest.cloud}% cloud</div>
        </div>
      </div>
      <div className="mt-4"><NdviSpark series={sat.series} /></div>
      <div className="mt-3 flex justify-end">
        <button onClick={() => { setOn(!on); onOverlay(!on) }} className="chip hover:border-white/25">{on ? <Eye size={12} /> : <EyeOff size={12} />} NDVI layer</button>
      </div>
    </>
  )
}

function SoilCard({ soil }) {
  const p = soil.properties
  return (
    <>
      <div className="grid grid-cols-4 gap-2">
        <Stat label="pH" value={fmt(p.phh2o, 1)} />
        <Stat label="Organic C" value={fmt(p.soc, 1)} sub="g/kg" />
        <Stat label="Total N" value={fmt(p.nitrogen, 2)} sub="g/kg" />
        <Stat label="CEC" value={fmt(p.cec, 1)} sub="cmol/kg" />
      </div>
      <div className="mt-3 flex h-3 overflow-hidden rounded-full">
        {[['sand', '#e2b85c'], ['silt', '#b59a62'], ['clay', '#8a5a3c']].map(([k, c]) => <div key={k} style={{ width: `${p[k]}%`, background: c }} />)}
      </div>
      <div className="num mt-1.5 flex justify-between text-[10.5px] text-bone/45"><span>sand {fmt(p.sand, 0)}%</span><span>silt {fmt(p.silt, 0)}%</span><span>clay {fmt(p.clay, 0)}%</span></div>
      <div className="mt-3 flex flex-wrap gap-1.5">{soil.texture && <span className="chip"><Layers size={11} />{soil.texture}</span>}</div>
      <p className="mt-3 text-[11px] text-bone/40">{soil.source}. For fertiliser doses use your Soil Health Card.</p>
    </>
  )
}

function ClimateCard({ climate, forecast, season }) {
  const s = SEASONS[season]
  return (
    <>
      <ClimateChart months={climate.months} highlight={s.months} />
      <div className="mt-2 flex justify-between text-[10.5px] text-bone/40">
        <span className="flex items-center gap-1.5"><i className="h-2 w-2 rounded-sm bg-sky" /> rainfall</span>
        <span className="flex items-center gap-1.5"><i className="h-0.5 w-3 bg-wheat" /> temperature</span>
        <span className="num">ERA5 · {climate.years} · {Math.round(climate.annual_rain)} mm/yr · ET₀ {Math.round(climate.annual_et0)} mm/yr</span>
      </div>
      {forecast && (
        <div className="mt-5 border-t border-white/[0.07] pt-4">
          <div className="mb-3 flex items-center justify-between">
            <div className="kicker">Next 7 days</div>
            <div className="num flex items-center gap-3 text-[11px] text-bone/50"><span className="flex items-center gap-1"><Sun size={11} />{forecast.now.temp}°</span><span className="flex items-center gap-1"><Wind size={11} />{forecast.now.wind} km/h</span></div>
          </div>
          <div className="grid grid-cols-7 gap-1">
            {forecast.days.map((d) => (
              <div key={d.date} className="rounded-lg bg-white/[0.03] px-1 py-2 text-center">
                <div className="text-[10px] text-bone/45">{new Date(d.date).toLocaleDateString('en-GB', { weekday: 'short' })}</div>
                <div className="num mt-1 text-[12.5px]">{Math.round(d.tmax)}°</div>
                <div className="num text-[10.5px] text-bone/40">{Math.round(d.tmin)}°</div>
                <div className={`num mt-1 text-[9.5px] ${d.rain > 0.5 ? 'text-sky' : 'text-bone/25'}`}>{d.rain > 0.5 ? `${d.rain.toFixed(0)}mm` : '·'}</div>
              </div>
            ))}
          </div>
        </div>
      )}
    </>
  )
}

function DistrictMix({ mix, district }) {
  if (!mix) return <p className="text-[13px] text-bone/55">District statistics are available for Punjab districts.</p>
  const rows = Object.entries(mix).sort((a, b) => b[1] - a[1]).slice(0, 7)
  const max = rows[0][1]
  return (
    <>
      <div className="space-y-2.5">
        {rows.map(([crop, share], i) => (
          <div key={crop}>
            <div className="mb-1 flex justify-between text-[12.5px]"><span className="capitalize text-bone/80">{crop}</span><span className="num text-[11px] text-bone/45">{pct(share, share < 0.01 ? 1 : 0)} of cropped area</span></div>
            <div className="h-1.5 overflow-hidden rounded-full bg-white/[0.06]">
              <motion.div className="h-full rounded-full bg-wheat" initial={{ width: 0 }} animate={{ width: `${Math.max(1.5, (share / max) * 100)}%` }} transition={{ delay: i * 0.05, duration: 0.8, ease }} />
            </div>
          </div>
        ))}
      </div>
      <p className="mt-4 text-[11px] text-bone/40">{district} · Govt. of India Area-Production-Yield statistics, 2012-13 to 2022-23 average.</p>
    </>
  )
}

function DetailedView({ rec, events, season, onOverlay, alerts, mandi, acres, yearPlan, alts, onSaveSowing }) {
  const { t } = useLang()
  const [selected, setSelected] = useState(rec.ranked[0]?.id)
  useEffect(() => setSelected(rec.ranked[0]?.id), [rec])
  const crop = rec.ranked.find((c) => c.id === selected) || rec.ranked[0]
  return (
    <>
      <Section i={0} kicker={`${season} · ranked for this field`} title="Crop ranking">
        <Ranking rec={rec} selected={selected} onSelect={setSelected} />
      </Section>
      <Section i={1} kicker="Selected crop" title={crop.name} right={<CropIcon crop={crop} size={30} />}>
        <CropDetail crop={crop} />
      </Section>
      <Section i={1} icon={CalendarDays} kicker="PAU sowing window · from today" title="When to sow"><SowNow crop={crop} /></Section>
      <Section i={1} icon={Wheat} kicker="Yield model · 80% band from held-out districts" title="Expected harvest on this field"><YieldCard crop={crop} acres={acres} /></Section>
      {rec.outlook?.months?.length > 0 && (
        <Section i={1} icon={CloudSun} kicker="ECMWF SEAS5 · 6-month seasonal forecast" title={`Coming season for ${crop.name.toLowerCase()}`}>
          <OutlookCard outlook={rec.outlook} crop={crop} />
        </Section>
      )}
      <Section i={1} icon={Droplets} kicker="PAU-cited methods · FAO-56 water balance" title="Water-saving methods for this crop"><WaterSavingCard crop={crop} acres={acres} /></Section>
      <Section i={1} kicker="Explainable AI · SHAP" title={`Why ${crop.name.toLowerCase()} here?`}><WhyBars crop={crop} /></Section>
      <Section i={1} icon={CalendarDays} kicker="PAU fertiliser + FAO-56 irrigation" title="Season plan"><SeasonCalendar crop={crop} onSaveSowing={(d) => onSaveSowing(crop.id, d)} /></Section>
      <DiaryHint />
      <Section i={1} icon={CalendarDays} kicker="Rotation · PAU windows + model ranking" title="Next 12 months on this field"><YearPlan plan={yearPlan} acres={acres} /></Section>
      <Section i={2} kicker="Agmarknet · live" title="Mandi prices today"><MandiCard price={mandi[crop.id]} msp={crop.econ?.msp} /></Section>
      <Section i={2} kicker="Next 7 days" title="Weather alerts"><AlertsBanner alerts={alerts} /></Section>
      <Section i={2} icon={Satellite} kicker="Sentinel-2 · NDVI" title="What the satellite sees">
        <SatelliteCard sat={events.satellite?.data} loading={!events.satellite || events.satellite.status === 'running'} onOverlay={onOverlay} />
      </Section>
      {events.soil?.data && <Section i={3} icon={Layers} kicker="Soil · SoilGrids 1 km" title="Beneath your field"><SoilCard soil={events.soil.data} /></Section>}
      {events.shc?.data && <Section i={3} icon={FlaskConical} kicker="Soil Health Card · lab tests" title="Nutrient status near you"><SoilTestsDetailed shc={events.shc.data} /></Section>}
      {events.climate?.data && <Section i={4} icon={Sun} kicker="Climate" title="Local climate normals"><ClimateCard climate={events.climate.data} forecast={events.forecast?.data} season={season} /></Section>}
      <Section i={5} icon={Shuffle} kicker="Climate twins · FAO GAEZ · Agmarknet 2021–26" title="Alternatives to wheat and paddy"><Diversify data={alts} acres={acres} /></Section>
      <Section i={5} icon={BookOpen} kicker="Ground truth" title="What your district actually sows"><DistrictMix mix={rec.district_mix} district={rec.place?.district} /></Section>
    </>
  )
}

/* ---------------------------------------------------------------- SHELL */
export default function Results({ rec, events, area, season, irrigation, objective, onSeason, onIrrigation, onObjective, onNewField, onOverlay, busy, geometry, savedFieldId, onSaved }) {
  const { t, lang, cropName } = useLang()
  const { user, call, setOpen } = useAuth()
  // the advice below follows the crop the farmer picks
  // sowable now/soon first (ranked), then crops whose window has passed (shown with their next window)
  const choices = useMemo(() => rec.ranked.slice(0, 5), [rec])
  const [pick, setPick] = useState(rec.ranked[0]?.id)
  useEffect(() => setPick(rec.ranked[0]?.id), [rec])
  const top = rec.ranked.find((c) => c.id === pick) || rec.ranked[0]
  const best = rec.ranked[0]
  const field = events.field?.data
  const alerts = useAlerts(field?.centroid[1], field?.centroid[0], top?.id, season)
  const mandi = useMandi(choices.map((c) => c.id))
  const yearPlan = useYearPlan(field, events.place?.data, null, irrigation, objective)
  const alts = useAlternatives(field, events.place?.data, irrigation, objective)
  const [saving, setSaving] = useState(false)
  const script = useMemo(() => {
    const name = cropName(top)
    const y = qRange(top)
    const a = area?.acre || 1
    const tot = `${Math.round(top.yield_lo_q_acre * a)} – ${Math.round(top.yield_hi_q_acre * a)}`
    const heat = top.forecast?.signals?.includes('heat_grainfill')
    const sp = top.sowing || {}
    const dl = sp.deadline ? shortDate(sp.deadline, lang) : ''
    const sowLine = {
      en: ['open', 'late', 'very_late'].includes(sp.status) ? `You can sow it now, until ${dl}${sp.varieties ? `, with ${sp.varieties}` : ''}.` : `Sow it from ${shortDate(sp.date, lang)}.`,
      pa: ['open', 'late', 'very_late'].includes(sp.status) ? `ਇਹ ਹੁਣੇ ${dl} ਤੱਕ ਬੀਜੀ ਜਾ ਸਕਦੀ ਹੈ${sp.varieties ? `, ਕਿਸਮਾਂ ${sp.varieties}` : ''}।` : `ਬਿਜਾਈ ${shortDate(sp.date, lang)} ਤੋਂ।`,
      hi: ['open', 'late', 'very_late'].includes(sp.status) ? `इसे अभी ${dl} तक बोया जा सकता है${sp.varieties ? `, किस्में ${sp.varieties}` : ''}।` : `बुवाई ${shortDate(sp.date, lang)} से।`,
    }
    return {
      en: `${top.id === best.id ? `For your field this ${season} season, the best crop is ${name}.` : `You chose ${name}. The best match for your field is ${cropName(best)}.`} Expected yield is ${y} quintal per acre. ${top.econ ? `Profit at MSP is about ${Math.round(top.econ.profit_acre)} rupees per acre.` : ''} It needs about ${top.water.irrigations} irrigations. ${sowLine.en} On your ${a.toFixed(1)} acres expect ${tot} quintals.${heat ? ' The forecast shows a warmer March, so keep a light irrigation ready at grain filling.' : ''}`,
      pa: `${top.id === best.id ? `ਇਸ ${t(season)} ਸੀਜ਼ਨ ਵਿੱਚ ਤੁਹਾਡੇ ਖੇਤ ਲਈ ਸਭ ਤੋਂ ਵਧੀਆ ਫ਼ਸਲ ${name} ਹੈ।` : `ਤੁਸੀਂ ${name} ਚੁਣੀ ਹੈ। ਤੁਹਾਡੇ ਖੇਤ ਲਈ ਸਭ ਤੋਂ ਵਧੀਆ ਫ਼ਸਲ ${cropName(best)} ਹੈ।`} ਝਾੜ ਲਗਭਗ ${y} ਕੁਇੰਟਲ ਪ੍ਰਤੀ ਏਕੜ ਹੋ ਸਕਦਾ ਹੈ। ${top.econ ? `MSP ਉੱਤੇ ਮੁਨਾਫ਼ਾ ਲਗਭਗ ${Math.round(top.econ.profit_acre)} ਰੁਪਏ ਪ੍ਰਤੀ ਏਕੜ।` : ''} ਲਗਭਗ ${top.water.irrigations} ਪਾਣੀ ਲੱਗਣਗੇ। ${sowLine.pa} ਤੁਹਾਡੇ ${a.toFixed(1)} ਏਕੜ ਵਿੱਚੋਂ ${tot} ਕੁਇੰਟਲ ਝਾੜ ਦੀ ਆਸ ਹੈ।${heat ? ' ਮੌਸਮ ਅਨੁਮਾਨ ਮੁਤਾਬਕ ਮਾਰਚ ਗਰਮ ਰਹੇਗਾ, ਦਾਣਾ ਭਰਨ ਵੇਲੇ ਹਲਕਾ ਪਾਣੀ ਲਾਉਣ ਲਈ ਤਿਆਰ ਰਹੋ।' : ''}`,
      hi: `${top.id === best.id ? `इस ${t(season)} सीज़न में आपके खेत के लिए सबसे अच्छी फ़सल ${name} है।` : `आपने ${name} चुनी है। आपके खेत के लिए सबसे अच्छी फ़सल ${cropName(best)} है।`} पैदावार लगभग ${y} क्विंटल प्रति एकड़ हो सकती है। ${top.econ ? `MSP पर मुनाफ़ा लगभग ${Math.round(top.econ.profit_acre)} रुपये प्रति एकड़।` : ''} लगभग ${top.water.irrigations} सिंचाई लगेंगी। ${sowLine.hi} आपके ${a.toFixed(1)} एकड़ से ${tot} क्विंटल पैदावार की उम्मीद है।${heat ? ' मौसम पूर्वानुमान के अनुसार मार्च गर्म रहेगा, दाना भरते समय हल्की सिंचाई के लिए तैयार रहें।' : ''}`,
    }[lang]
  }, [top, lang, season, area]) // eslint-disable-line react-hooks/exhaustive-deps

  // record this advice in the farmer's history once per plan
  const recorded = useRef(null)
  useEffect(() => {
    if (!user || !best || recorded.current === rec) return
    recorded.current = rec
    call('/history', { method: 'POST', body: JSON.stringify({ field_id: savedFieldId, season, irrigation, objective, top_crop: best.id,
      summary: { yield_q_acre: qRange(best), profit_acre: best.econ?.profit_acre, irrigations: best.water.irrigations } }) }).catch(() => {})
  }, [rec, user]) // eslint-disable-line react-hooks/exhaustive-deps

  const saveField = async () => {
    if (!user) { setOpen(true); return }
    setSaving(true)
    try {
      const name = `${place.village || place.district || 'Field'} · ${area?.acre.toFixed(1)} ${t('acres')}`
      const r = await call('/fields', { method: 'POST', body: JSON.stringify({ name, geometry, area_acre: area?.acre, village: place.village, district: place.district, state: place.state }) })
      onSaved?.(r.id)
      return r.id
    } finally { setSaving(false) }
  }
  // "Already sown on …" -> record it on the saved field and open its crop diary
  const navigate = useNavigate()
  const saveSowing = async (cropId, date) => {
    if (!user) { setOpen(true); return }
    const fid = savedFieldId || await saveField()
    if (!fid) return
    await call(`/fields/${fid}/planting`, { method: 'POST', body: JSON.stringify({ crop: cropId, sown_on: date, season }) })
    navigate(`/field/${fid}?tab=ask`)
  }
  const place = events.place?.data || {}
  const [mode, setMode] = useState(() => localStorage.getItem('agrisense.mode') || 'simple')
  useEffect(() => localStorage.setItem('agrisense.mode', mode), [mode])
  const scroller = useRef(null)
  const bestProb = Math.max(...rec.ranked.map((c) => Math.max(c.p_land, c.p_local)))
  const lowSignal = bestProb < 0.2
  const proven = rec.ranked.find((c) => c.suitability > 0.6)
  const uncommonTop = !lowSignal && rec.ranked[0].suitability < 0.3 && proven && proven.id !== rec.ranked[0].id

  return (
    <motion.aside
      initial={{ opacity: 0, x: 60, filter: 'blur(12px)' }}
      animate={{ opacity: 1, x: 0, filter: 'blur(0px)', transition: { duration: 0.9, ease } }}
      exit={{ opacity: 0, x: 40, transition: { duration: 0.4 } }}
      className="scroll-slim absolute inset-x-0 bottom-0 top-[30vh] z-20 flex flex-col overflow-y-auto overscroll-contain rounded-t-[28px] glass shadow-[0_-12px_40px_rgba(0,0,0,.45)] md:inset-x-auto md:bottom-4 md:right-4 md:top-20 md:w-[min(60vw,900px)] md:overflow-hidden md:rounded-3xl md:shadow-none"
    >
      <div className="border-b border-white/[0.07] px-4 pb-4 pt-2.5 md:px-5 md:pt-5">
        <div className="mx-auto mb-3 h-1 w-10 rounded-full bg-white/25 md:hidden" aria-hidden />
        <div className="flex items-start justify-between gap-3">
          <div className="min-w-0">
            <div className="flex items-center gap-1.5 text-[12px] text-bone/50"><MapPin size={12} className="text-leaf" />{place.state}</div>
            <h1 className="mt-1 truncate text-[21px] font-medium tracking-tight md:text-[22px]">{[place.village, place.district].filter(Boolean).join(', ') || 'Your field'}</h1>
            <div className="num mt-0.5 text-[11.5px] text-bone/45">{area?.acre.toFixed(2)} {t('acres')} · {area?.kanal.toFixed(1)} {t('kanal')}</div>
          </div>
          <div className="shrink-0">
            <Segmented size="sm" value={mode} onChange={setMode} options={[{ value: 'simple', label: t('simple') }, { value: 'detailed', label: t('detailed') }]} />
          </div>
        </div>
        <div className="mt-3 flex gap-2">
          <button onClick={saveField} disabled={saving || savedFieldId} className={`chip flex-1 justify-center py-2 text-[12.5px] hover:border-white/25 sm:flex-none sm:py-1 sm:text-[11.5px] ${savedFieldId ? 'border-leaf/40 text-leaf' : ''}`}>
            {savedFieldId ? <Check size={13} /> : <BookmarkPlus size={13} />} {savedFieldId ? t('saved') : t('saveField')}
          </button>
          <button onClick={onNewField} className="chip flex-1 justify-center py-2 text-[12.5px] hover:border-white/25 sm:flex-none sm:py-1 sm:text-[11.5px]"><Plus size={13} /> {t('newField')}</button>
        </div>
        <div className="mt-3 grid gap-2 sm:grid-cols-2">
          <Segmented size="sm" value={season} onChange={onSeason} options={Object.keys(SEASONS).map((k) => ({ value: k, label: t(k) }))} />
          <Segmented size="sm" value={irrigation} onChange={onIrrigation} options={['rainfed', 'partial', 'assured'].map((k) => ({ value: k, label: t(k) }))} />
        </div>
        <div className="mt-2">
          <Segmented size="sm" value={objective} onChange={onObjective} options={['balanced', 'profit', 'water', 'low_cost'].map((k) => ({ value: k, label: t(k) }))} />
        </div>
      </div>

      <div ref={scroller} className={`scroll-slim relative space-y-3 px-3 py-4 transition-opacity sm:p-4 md:flex-1 md:overflow-y-auto md:p-5 ${busy ? 'opacity-50' : ''}`} lang={lang}>
        {lowSignal && (
          <div className="flex gap-2.5 rounded-xl border border-wheat/25 bg-wheat/[0.06] p-3 text-[12px] leading-relaxed text-wheat/90">
            <TriangleAlert size={15} className="mt-0.5 shrink-0" />
            None of the {season} crops is a strong match for this location — treat the ranking as indicative.
          </div>
        )}
        {uncommonTop && (
          <div className="flex gap-2.5 rounded-xl border border-sky/25 bg-sky/[0.06] p-3 text-[13px] leading-relaxed text-sky/90">
            <TriangleAlert size={15} className="mt-0.5 shrink-0" />
            <span>{t('uncommonPick')} <b>{proven.name}</b></span>
          </div>
        )}
        {mode === 'simple'
          ? <SimpleView rec={rec} events={events} season={season} alerts={alerts} mandi={mandi} onPrint={() => window.print()} script={script} acres={area?.acre} yearPlan={yearPlan} alts={alts}
              crop={top} pick={top.id} onPick={setPick} choices={choices} onSaveSowing={saveSowing} />
          : <DetailedView rec={rec} events={events} season={season} onOverlay={onOverlay} alerts={alerts} mandi={mandi} acres={area?.acre} yearPlan={yearPlan} alts={alts} onSaveSowing={saveSowing} />}
        <p className="px-2 pb-4 pt-2 text-center text-[11px] leading-relaxed text-bone/35">{t('disclaimer')}</p>
      </div>
      {createPortal(<PrintReport rec={rec} crop={top} events={events} area={area} season={season} cropName={cropName} t={t} yearPlan={yearPlan} alts={alts} />, document.body)}
    </motion.aside>
  )
}
