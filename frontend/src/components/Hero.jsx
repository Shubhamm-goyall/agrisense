import { motion } from 'framer-motion'
import { ArrowRight, Satellite } from 'lucide-react'
import { Link } from 'react-router-dom'
import { useLang } from '../lib/i18n.jsx'
import { LangSwitch } from './TopBar.jsx'

const word = {
  hidden: { opacity: 0, y: 40, filter: 'blur(12px)' },
  show: (i) => ({ opacity: 1, y: 0, filter: 'blur(0px)', transition: { delay: 0.35 + i * 0.09, duration: 1.1, ease: [0.16, 0.8, 0.2, 1] } }),
}

const STATS = [
  ['10 m', 'statSat'],
  ['1 km', 'statSoil'],
  ['30 yr', 'statClimate'],
  ['664', 'statDistricts'],
]

export default function Hero({ onStart }) {
  const { t, lang } = useLang()
  const line1 = t('hero1').split(' ')
  return (
    <motion.section
      className="pointer-events-none absolute inset-0 z-20 flex flex-col justify-end bg-gradient-to-t from-ink-950 via-ink-950/70 via-45% to-transparent to-70% px-6 pb-10 md:bg-none md:px-14 md:pb-14"
      exit={{ opacity: 0, y: -30, filter: 'blur(10px)', transition: { duration: 0.8 } }}
    >
      <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1, transition: { delay: 0.2, duration: 1 } }} className="kicker mb-6 hidden items-center gap-3 md:flex">
        <Satellite size={13} className="text-leaf" /> {t('kicker')}
      </motion.div>

      <h1 className={`${lang === 'en' ? 'display' : 'font-semibold leading-[1.05] tracking-tight'} max-w-[14ch] text-[clamp(54px,10.5vw,168px)] text-bone [text-shadow:0_2px_30px_rgba(4,8,6,.8)]`} key={lang}>
        {line1.map((w, i) => (
          <motion.span key={w} custom={i} variants={word} initial="hidden" animate="show" className="mr-[0.22em] inline-block">{w}</motion.span>
        ))}
        <br />
        <motion.span custom={3} variants={word} initial="hidden" animate="show" className={`inline-block text-leaf ${lang === 'en' ? 'italic' : ''}`}>{t('hero2')}</motion.span>
      </h1>

      <div className="mt-8 flex flex-col gap-8 md:flex-row md:items-end md:justify-between">
        <motion.p
          initial={{ opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0, transition: { delay: 1.1, duration: 0.9 } }}
          className="max-w-[46ch] text-[15.5px] leading-relaxed text-bone/70"
        >
          {t('heroSub')}
        </motion.p>
        <motion.div
          initial={{ opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0, transition: { delay: 1.35, duration: 0.9 } }}
          className="pointer-events-auto flex flex-col gap-3 sm:flex-row sm:flex-wrap sm:items-center"
        >
          <button onClick={onStart} className="btn-primary group w-full justify-center py-4 text-[16px] sm:w-auto sm:py-3 sm:text-[15px]">
            {t('findField')} <ArrowRight size={17} className="transition-transform group-hover:translate-x-1" />
          </button>
          <Link to="/lab" className="btn-ghost w-full justify-center sm:w-auto">{t('howModel')}</Link>
          <LangSwitch className="self-center sm:hidden" />
        </motion.div>
      </div>

      <motion.div
        initial={{ opacity: 0 }} animate={{ opacity: 1, transition: { delay: 1.7, duration: 1 } }}
        className="mt-12 hidden grid-cols-4 gap-px overflow-hidden rounded-2xl border border-white/10 bg-white/10 md:grid"
      >
        {STATS.map(([v, l]) => (
          <div key={l} className="bg-ink-950/70 px-5 py-4 backdrop-blur-md">
            <div className="num text-[22px] text-bone">{v}</div>
            <div className="mt-0.5 text-[12.5px] text-bone/55">{t(l)}</div>
          </div>
        ))}
      </motion.div>
    </motion.section>
  )
}
