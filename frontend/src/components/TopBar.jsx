import { Link, useLocation } from 'react-router-dom'
import { LANGS, useLang } from '../lib/i18n.jsx'
import { AccountButton } from './Account.jsx'

export function Logo({ className = '', iconOnly = false }) {
  return (
    <Link to="/" aria-label="AgriSense" className={`group flex items-center gap-2.5 ${iconOnly ? 'h-10 w-10 justify-center rounded-full glass' : ''} ${className}`}>
      <svg viewBox="0 0 32 32" className="h-7 w-7">
        <circle cx="16" cy="16" r="15" fill="none" stroke="rgba(200,241,105,.35)" />
        <circle cx="16" cy="16" r="10.5" fill="none" stroke="rgba(200,241,105,.18)" strokeDasharray="2 3" className="origin-center animate-[spin_14s_linear_infinite]" />
        <path d="M16 7c-5 4-7 9-6 15 4-1 7-4 8-9 1 5 0 9-2 13" stroke="#c8f169" strokeWidth="2.2" fill="none" strokeLinecap="round" />
      </svg>
      {!iconOnly && <span className="text-[17px] font-semibold tracking-tight">Agri<span className="text-leaf">Sense</span></span>}
    </Link>
  )
}

const SHORT = { pa: 'ਪੰ', hi: 'हि', en: 'En' }

export function LangSwitch({ className = '', compact = false }) {
  const { lang, setLang } = useLang()
  return (
    <div className={`flex items-center gap-0.5 rounded-full glass p-1 text-[13px] ${className}`}>
      {LANGS.map((l) => (
        <button key={l.id} onClick={() => setLang(l.id)} aria-pressed={lang === l.id} aria-label={l.label}
          className={`rounded-full ${compact ? 'px-2.5 py-1.5' : 'px-3 py-1.5'} transition ${lang === l.id ? 'bg-leaf font-semibold text-ink-950' : 'text-bone/65 hover:text-bone'}`}>{compact ? SHORT[l.id] : l.label}</button>
      ))}
    </div>
  )
}

export default function TopBar({ hud, phase }) {
  const loc = useLocation()
  return (
    <header className="pointer-events-none absolute inset-x-0 top-0 z-30 flex items-center justify-between gap-2 px-3 py-3 sm:px-5 sm:py-4 md:px-8 md:py-5">
      <div className="pointer-events-auto">
        {phase === 'intro' ? <Logo /> : <><Logo iconOnly className="sm:hidden" /><Logo className="hidden sm:flex" /></>}
      </div>
      <div className="hidden items-center gap-6 xl:flex">
        {hud && (
          <div className="num flex gap-4 text-[10.5px] uppercase tracking-[0.18em] text-bone/45">
            <span>{Math.abs(hud.lat).toFixed(4)}°{hud.lat >= 0 ? 'N' : 'S'}</span>
            <span>{Math.abs(hud.lng).toFixed(4)}°{hud.lng >= 0 ? 'E' : 'W'}</span>
            <span>Z {hud.zoom.toFixed(1)}</span>
            <span className="flex items-center gap-1.5"><i className="h-1.5 w-1.5 rounded-full bg-leaf shadow-[0_0_8px_#c8f169]" />{phase === 'analyzing' ? 'Scanning' : 'Live'}</span>
          </div>
        )}
      </div>
      <div className="pointer-events-auto flex items-center gap-2">
      <LangSwitch className="hidden sm:flex" />
      {phase !== 'intro' && <LangSwitch className="flex sm:hidden" compact />}
      <AccountButton />
      <nav className={`items-center gap-1 rounded-full glass p-1 text-[13px] ${phase === 'intro' ? 'flex' : 'hidden sm:flex'}`}>
        <Link to="/" className={`whitespace-nowrap rounded-full px-3 py-1.5 transition lg:px-4 ${loc.pathname === '/' ? 'bg-white/10 text-bone' : 'text-bone/60 hover:text-bone'}`}><span className="hidden lg:inline">Field studio</span><span className="lg:hidden">Field</span></Link>
        <Link to="/lab" className={`whitespace-nowrap rounded-full px-3 py-1.5 transition lg:px-4 ${loc.pathname === '/lab' ? 'bg-white/10 text-bone' : 'text-bone/60 hover:text-bone'}`}><span className="hidden lg:inline">Model lab</span><span className="lg:hidden">Lab</span></Link>
      </nav>
      </div>
    </header>
  )
}
