import { AnimatePresence, motion } from 'framer-motion'
import { BookOpen, History, Loader2, LogOut, MapPinned, Trash2, UserRound, X } from 'lucide-react'
import { Link } from 'react-router-dom'
import { useEffect, useState } from 'react'
import { useAuth } from '../lib/auth.jsx'
import { shortDate, useLang } from '../lib/i18n.jsx'
import CropIcon from './CropIcon.jsx'

export function AccountButton() {
  const { user, setOpen } = useAuth()
  const { t } = useLang()
  return (
    <button onClick={() => setOpen(true)} aria-label={user ? user.name : t('login')}
      className="flex h-10 items-center gap-2 rounded-full glass px-3 text-[13px] text-bone/85 hover:text-bone sm:px-3.5">
      <UserRound size={16} className="text-leaf" /> <span className="max-w-[9ch] truncate">{user ? user.name.split(' ')[0] : t('login')}</span>
    </button>
  )
}

function LoginForm() {
  const { auth } = useAuth()
  const { t, lang } = useLang()
  const [mode, setMode] = useState('login')
  const [phone, setPhone] = useState('')
  const [pin, setPin] = useState('')
  const [name, setName] = useState('')
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState(null)
  const submit = async (e) => {
    e.preventDefault()
    setBusy(true); setErr(null)
    try { await auth(mode, { phone, pin, name, lang }) } catch (x) { setErr(x.message) } finally { setBusy(false) }
  }
  const input = 'w-full rounded-xl border border-white/10 bg-white/[0.04] px-4 py-3.5 text-[17px] outline-none focus:border-leaf/50'
  return (
    <form onSubmit={submit} className="space-y-3">
      <p className="text-[13.5px] text-bone/60">{t('loginToSave')}</p>
      {mode === 'register' && <input className={input} placeholder={t('yourName')} value={name} onChange={(e) => setName(e.target.value)} autoComplete="name" />}
      <input className={`${input} num`} placeholder={t('phone')} inputMode="numeric" value={phone} onChange={(e) => setPhone(e.target.value)} autoComplete="tel" />
      <input className={`${input} num tracking-[0.4em]`} placeholder={t('pin')} inputMode="numeric" type="password" maxLength={6} value={pin} onChange={(e) => setPin(e.target.value.replace(/\D/g, ''))} />
      {err && <div className="rounded-xl border border-ember/30 bg-ember/10 p-3 text-[13px] text-ember">{err}</div>}
      <button disabled={busy} className="btn-primary w-full justify-center py-3.5 text-[16px]">
        {busy && <Loader2 size={16} className="animate-spin" />} {mode === 'login' ? t('login') : t('register')}
      </button>
      <button type="button" onClick={() => { setMode(mode === 'login' ? 'register' : 'login'); setErr(null) }}
        className="w-full text-center text-[13px] text-bone/55 hover:text-bone">{mode === 'login' ? t('newAccount') : t('haveAccount')}</button>
    </form>
  )
}

function MyStuff({ onOpenField }) {
  const { user, call, logout, setOpen } = useAuth()
  const { t, lang } = useLang()
  const [fields, setFields] = useState(null)
  const [hist, setHist] = useState(null)
  const [crops, setCrops] = useState({})
  useEffect(() => {
    call('/fields').then(setFields).catch(() => setFields([]))
    call('/history').then(setHist).catch(() => setHist([]))
    fetch('/api/knowledge').then((r) => r.json()).then((k) => setCrops(k.crops))
  }, [call])
  const name = (id) => (crops[id] ? (lang === 'pa' ? crops[id].pa : lang === 'hi' ? crops[id].hi : crops[id].en) : id)
  const date = (ts) => shortDate(new Date(ts * 1000), lang, true)
  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div><div className="text-[19px] font-medium">{user.name}</div><div className="num text-[12px] text-bone/45">{user.phone}</div></div>
        <button onClick={logout} className="chip hover:border-white/25"><LogOut size={12} /> {t('logout')}</button>
      </div>
      <div>
        <div className="kicker mb-2 flex items-center gap-2"><MapPinned size={12} className="text-leaf" /> {t('myFields')}</div>
        {fields === null ? <Loader2 className="animate-spin text-leaf" size={18} /> : fields.length === 0 ? (
          <p className="text-[13.5px] text-bone/55">{t('noFields')}</p>
        ) : (
          <div className="space-y-2">
            {fields.map((f) => (
              <div key={f.id} className="flex items-center gap-3 rounded-2xl border border-white/[0.07] bg-ink-900/60 p-3.5">
                <div className="min-w-0 flex-1">
                  <div className="truncate text-[15.5px]">{f.name}</div>
                  <div className="num text-[11.5px] text-bone/45">{[f.village, f.district].filter(Boolean).join(', ')} · {f.area_acre?.toFixed(2)} {t('acres')}</div>
                  {f.planting ? (
                    <div className="mt-1 flex items-center gap-1.5 text-[12px] text-leaf"><CropIcon crop={crops[f.planting.crop]} size={14} /> {name(f.planting.crop)} · {t('sownOn')} {shortDate(f.planting.sown_on, lang)}</div>
                  ) : f.last_crop && <div className="mt-1 flex items-center gap-1.5 text-[12px] text-bone/55"><CropIcon crop={crops[f.last_crop]} size={14} /> {name(f.last_crop)}</div>}
                  <Link to={`/field/${f.id}`} onClick={() => setOpen(false)} className="mt-2 inline-flex items-center gap-1.5 text-[12.5px] text-leaf underline decoration-leaf/40 underline-offset-2 hover:decoration-leaf">
                    <BookOpen size={12} /> {t('cropDiary')}
                  </Link>
                </div>
                <button onClick={() => { onOpenField(f); setOpen(false) }} className="btn-primary px-4 py-2 text-[13px]">{t('open')}</button>
                <button aria-label={t('remove')} onClick={async () => { await call(`/fields/${f.id}`, { method: 'DELETE' }); setFields(fields.filter((x) => x.id !== f.id)) }}
                  className="rounded-full p-2 text-bone/40 hover:bg-white/5 hover:text-ember"><Trash2 size={15} /></button>
              </div>
            ))}
          </div>
        )}
      </div>
      <div>
        <div className="kicker mb-2 flex items-center gap-2"><History size={12} className="text-leaf" /> {t('history')}</div>
        {(hist || []).length === 0 ? <p className="text-[13px] text-bone/45">—</p> : (
          <ul className="space-y-1.5">
            {hist.slice(0, 15).map((h) => (
              <li key={h.id} className="flex items-center gap-3 rounded-xl px-2 py-2 text-[13.5px] hover:bg-white/[0.03]">
                <CropIcon crop={crops[h.top_crop]} size={18} />
                <span className="flex-1 truncate">{name(h.top_crop)} <span className="text-bone/40">· {h.field_name || '—'} · {t(h.season)}</span></span>
                <span className="num text-[11px] text-bone/40">{date(h.created)}</span>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  )
}

export default function AccountDrawer({ onOpenField }) {
  const { user, open, setOpen } = useAuth()
  const { t } = useLang()
  return (
    <AnimatePresence>
      {open && (
        <motion.div className="fixed inset-0 z-50 flex justify-end bg-ink-950/60 backdrop-blur-sm" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}
          onClick={() => setOpen(false)}>
          <motion.aside onClick={(e) => e.stopPropagation()} initial={{ x: 60, opacity: 0 }} animate={{ x: 0, opacity: 1 }} exit={{ x: 60, opacity: 0 }}
            className="scroll-slim h-full w-full max-w-[440px] overflow-y-auto glass p-6">
            <div className="mb-5 flex items-center justify-between">
              <h2 className="text-[24px] font-semibold">{user ? t('myFields') : t('login')}</h2>
              <button onClick={() => setOpen(false)} className="rounded-full p-2 hover:bg-white/5" aria-label="close"><X size={18} /></button>
            </div>
            {user ? <MyStuff onOpenField={onOpenField} /> : <LoginForm />}
          </motion.aside>
        </motion.div>
      )}
    </AnimatePresence>
  )
}
