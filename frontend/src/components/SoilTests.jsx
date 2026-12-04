import { motion } from 'framer-motion'
import { FlaskConical, Info, MapPin } from 'lucide-react'
import { useLang } from '../lib/i18n.jsx'
import { ADVICE, NUT, SHC_TEXT, basis, outOfTen } from '../lib/shc.js'

const LEVEL_COLORS = {
  Low: '#ff7a59', Deficient: '#ff7a59', Saline: '#ff7a59', Acidic: '#c084fc', Alkaline: '#f3c969',
  Medium: '#f3c969', Neutral: '#c8f169', High: '#c8f169', Sufficient: '#c8f169', 'Non Saline': '#c8f169',
}

/** Ten dots: the filled ones are tests that came back in the problem class. */
function TenDots({ share }) {
  const bad = Math.round(share * 10)
  return (
    <div className="flex gap-1">
      {Array.from({ length: 10 }).map((_, i) => (
        <motion.span key={i} initial={{ scale: 0 }} animate={{ scale: 1 }} transition={{ delay: 0.15 + i * 0.03 }}
          className="h-3.5 w-3.5 rounded-full" style={{ background: i < bad ? '#ff7a59' : 'rgba(255,255,255,.12)' }} />
      ))}
    </div>
  )
}

function Basis({ shc }) {
  const { lang } = useLang()
  return (
    <div className="flex items-start gap-2 text-[12.5px] text-bone/55">
      <MapPin size={13} className="mt-0.5 shrink-0 text-leaf" />
      <span>{basis(shc, lang)} · {shc.years}</span>
    </div>
  )
}

export function SoilTestsSimple({ shc }) {
  const { lang } = useLang()
  const L = (o) => o[lang] || o.en
  return (
    <div>
      <Basis shc={shc} />
      {shc.concerns.length === 0 ? (
        <p className="mt-4 text-[15px] text-leaf">{L(SHC_TEXT.none)}</p>
      ) : (
        <div className="mt-4 space-y-3">
          {shc.concerns.slice(0, 3).map((c) => (
            <div key={c.key} className="rounded-2xl border border-white/[0.07] bg-ink-900/70 p-4">
              <div className="flex items-center justify-between gap-3">
                <div className="text-[17px] text-bone">{L(NUT[c.key])}</div>
                <TenDots share={c.bad_share} />
              </div>
              <div className="mt-1 text-[13px] text-ember">{outOfTen(c.key, c.bad_share, lang)}</div>
              <p className="mt-2 text-[14px] leading-relaxed text-bone/75">{L(ADVICE[c.key])}</p>
            </div>
          ))}
        </div>
      )}
      <p className="mt-4 flex gap-2 text-[12px] leading-relaxed text-bone/45"><Info size={13} className="mt-0.5 shrink-0" />{L(SHC_TEXT.ownCard)}</p>
    </div>
  )
}

export function SoilTestsDetailed({ shc }) {
  const { lang } = useLang()
  return (
    <div>
      <Basis shc={shc} />
      <div className="mt-4 space-y-3">
        {shc.nutrients.map((n) => (
          <div key={n.key}>
            <div className="mb-1 flex justify-between text-[12px]">
              <span className={n.concern ? 'text-ember' : 'text-bone/70'}>{NUT[n.key]?.[lang] || n.name}</span>
              <span className="num text-[10.5px] text-bone/40">{n.n.toLocaleString('en-IN')} samples</span>
            </div>
            <div className="flex h-2.5 overflow-hidden rounded-full bg-white/[0.05]">
              {Object.entries(n.shares).map(([lvl, s]) => s > 0 && (
                <motion.div key={lvl} title={`${lvl}: ${(s * 100).toFixed(0)}%`} style={{ background: LEVEL_COLORS[lvl] || '#94a3b8', opacity: n.bad.includes(lvl) ? 1 : 0.55 }}
                  initial={{ flexGrow: 0 }} animate={{ flexGrow: s }} transition={{ duration: 0.8 }} />
              ))}
            </div>
            <div className="num mt-1 flex flex-wrap gap-x-3 text-[10px] text-bone/40">
              {Object.entries(n.shares).map(([lvl, s]) => <span key={lvl}>{lvl} {(s * 100).toFixed(0)}%</span>)}
            </div>
          </div>
        ))}
      </div>
      {shc.level === 'nearby' && (
        <div className="mt-4 flex flex-wrap gap-1.5">
          {shc.villages.map((v) => <span key={v.name + v.km} className="chip num">{v.name} · {v.km} km</span>)}
        </div>
      )}
      <p className="mt-3 flex gap-2 text-[11px] leading-relaxed text-bone/40">
        <FlaskConical size={12} className="mt-0.5 shrink-0" />
        {shc.source}. Village-level counts of lab results; no individual readings or GPS points are published, so villages are located by name and checked against their district.
      </p>
    </div>
  )
}
