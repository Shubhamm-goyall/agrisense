/* Crop diary for a saved field: what was sown and when, where the crop is in its season, the next jobs,
   live weather alerts, the farm assistant, and every question asked about this field. */
import { motion } from 'framer-motion'
import { ArrowLeft, CalendarDays, Camera, Loader2, Mic, MapPin, MessageCircleQuestion, Sprout, Wheat } from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { AnswerCard, Avatar, Composer, Thinking } from '../components/Assistant.jsx'
import CropIcon from '../components/CropIcon.jsx'
import { AlertsBanner, PRODUCT } from '../components/Extras.jsx'
import { LangSwitch, Logo } from '../components/TopBar.jsx'
import AccountDrawer, { AccountButton } from '../components/Account.jsx'
import { useAuth } from '../lib/auth.jsx'
import { shortDate, useLang } from '../lib/i18n.jsx'

const EV_COLOR = { sow: 'text-leaf', fertilizer: 'text-wheat', irrigation: 'text-sky', harvest: 'text-ember' }
function Card({ icon: Icon, kicker, children, i = 0 }) {
  return (
    <motion.section initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0, transition: { delay: 0.05 * i } }}
      className="rounded-3xl border border-white/[0.08] bg-white/[0.025] p-4 sm:p-5">
      {kicker && <div className="kicker mb-3 flex items-center gap-2">{Icon && <Icon size={13} className="text-leaf" />}{kicker}</div>}
      {children}
    </motion.section>
  )
}

function StartDiary({ fid, crops, onDone }) {
  const { t, lang } = useLang()
  const { call } = useAuth()
  const today = new Date().toISOString().slice(0, 10)
  const [crop, setCrop] = useState('wheat')
  const [date, setDate] = useState(today)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState(null)
  const name = (c) => (lang === 'pa' ? c.pa : lang === 'hi' ? c.hi : c.en)
  const submit = async () => {
    setBusy(true); setErr(null)
    try { await call(`/fields/${fid}/planting`, { method: 'POST', body: JSON.stringify({ crop, sown_on: date }) }); onDone() }
    catch (x) { setErr(x.message) } finally { setBusy(false) }
  }
  return (
    <div className="space-y-3">
      <div className="text-[17px]">{t('whatSown')}</div>
      <div className="flex flex-wrap gap-1.5">
        {Object.entries(crops).map(([id, c]) => (
          <button key={id} onClick={() => setCrop(id)}
            className={`chip gap-1.5 ${crop === id ? 'border-leaf/60 bg-leaf/15 text-leaf' : 'hover:border-white/25'}`}><CropIcon crop={c} size={14} /> {name(c)}</button>
        ))}
      </div>
      <label className="flex items-center gap-3 text-[14px] text-bone/70">{t('sownOn')}
        <input type="date" value={date} max={today} onChange={(e) => setDate(e.target.value)}
          className="num rounded-lg border border-white/10 bg-white/[0.05] px-2.5 py-1.5 text-bone outline-none [color-scheme:dark] focus:border-leaf/50" />
      </label>
      {err && <div className="rounded-xl border border-ember/30 bg-ember/10 p-3 text-[13px] text-ember">{err}</div>}
      <button onClick={submit} disabled={busy || !date} className="btn-primary px-5 py-3 text-[15px]">
        {busy ? <Loader2 size={15} className="animate-spin" /> : <Sprout size={15} />} {t('startDiary')}
      </button>
    </div>
  )
}

function Plan({ cal }) {
  const { t, lang } = useLang()
  const events = cal.events.filter((e) => e.type !== 'irrigation' || e.status !== 'done')
  const next = cal.events.find((e) => e.status !== 'done')
  return (
    <ol className="relative space-y-2 border-l border-white/10 pl-5">
      {events.map((e, i) => {
        const done = e.status === 'done'
        const isNext = e === next
        return (
          <li key={i} className={`relative ${isNext ? '-mx-2 rounded-xl bg-leaf/[0.08] px-2 py-1.5 ring-1 ring-leaf/30' : ''} ${done ? 'opacity-45' : ''}`}>
            <span className={`absolute top-2 h-2.5 w-2.5 rounded-full ${done ? 'bg-bone/40' : 'bg-leaf'} ${isNext ? '-left-[17px] top-3' : '-left-[25px]'}`} />
            <div className="flex items-baseline gap-3">
              <span className="num w-14 shrink-0 text-[12px] text-bone/50">{shortDate(e.date, lang)}</span>
              <div className={`min-w-0 text-[14px] ${done ? 'line-through decoration-white/20' : ''}`}>
                {isNext && <span className="mr-1.5 rounded-full bg-leaf px-1.5 py-0.5 text-[10.5px] font-medium text-ink-950">{t('nextTask')}</span>}
                <span className={EV_COLOR[e.type]}>{t(`ev_${e.type}`)}{e.type === 'irrigation' ? ` ${e.n}` : ''}</span>
                {e.type === 'fertilizer' && (
                  <span className="text-bone/80"> — {e.items.map(([p, kg]) => `${PRODUCT[p]?.[lang] || p} ${kg} ${t('perAcreKg')}`).join(' + ')}
                    <span className="block text-[12px] text-bone/45">{e.when?.[lang] || e.when?.en}</span>
                  </span>
                )}
              </div>
            </div>
          </li>
        )
      })}
    </ol>
  )
}

/* The farmer's question, right-aligned like a chat message. */
function QuestionBubble({ text, voice, photo, when }) {
  const { t } = useLang()
  return (
    <div className="flex justify-end">
      <div className="max-w-[82%] rounded-3xl rounded-br-md bg-leaf px-4 py-3 text-ink-950 shadow-md shadow-leaf/10">
        {photo && <img src={photo} alt="" className="mb-2 max-h-48 rounded-2xl object-cover" />}
        {(voice || when) && (
          <div className="mb-1 flex items-center gap-2 text-[11.5px] font-medium text-ink-950/60">
            {voice && <span className="flex items-center gap-1"><Mic size={12} /> {t('askedVoice')}</span>}
            {when && <span className="num ml-auto">{when}</span>}
          </div>
        )}
        <div className="text-[16px] leading-snug">{text || (voice ? '…' : '')}</div>
      </div>
    </div>
  )
}

function Chat({ d, crop, pl, onAnswered }) {
  const { t, lang, cropName } = useLang()
  const turns = [...d.questions].reverse() // oldest first, like a chat
  const [pending, setPending] = useState(null)
  const end = useRef(null)
  useEffect(() => { end.current?.scrollIntoView({ behavior: 'smooth', block: 'end' }) }, [turns.length, pending])
  const when = (ts) => `${shortDate(new Date(ts * 1000), lang)} · ${new Date(ts * 1000).toTimeString().slice(0, 5)}`
  return (
    <div className="flex min-h-[calc(100svh-190px)] flex-col">
      <div className="mb-4 flex items-center gap-3 rounded-3xl border border-white/[0.08] bg-gradient-to-r from-leaf/[0.10] to-transparent p-4">
        <Avatar size={46} />
        <div className="min-w-0 flex-1">
          <div className="text-[18px] font-semibold">{t('assistantName')}</div>
          <div className="truncate text-[13px] text-bone/60">
            {cropName({ ...crop, name: crop.en })} · {t('dayN')} {Math.max(0, pl.days_since_sowing)} · <span className="text-leaf">{t(`st_${pl.stage.split(' ')[0]}`)}</span>
          </div>
        </div>
        <CropIcon crop={crop} size={34} />
      </div>

      <div className="flex-1 space-y-5 pb-4">
        {turns.length === 0 && !pending && (
          <div className="flex items-start gap-2.5">
            <Avatar />
            <div className="rounded-3xl rounded-tl-md border border-white/10 bg-white/[0.04] p-4 text-[16px] leading-relaxed text-bone/90">
              {t('chatWelcome')}
            </div>
          </div>
        )}
        {turns.map((q, i) => (
          <div key={q.id} className="space-y-3">
            <QuestionBubble text={q.transcript} voice={q.kind?.includes('voice')} when={when(q.created)} />
            <AnswerCard a={{ ...q.answer, id: q.id, speech_url: q.speech_url }} latest={i === turns.length - 1} />
          </div>
        ))}
        {pending && (
          <div className="space-y-3">
            <QuestionBubble text={pending.text} voice={pending.voice} photo={pending.photo} />
            <Thinking />
          </div>
        )}
        <div ref={end} />
      </div>

      <div className="sticky bottom-0 z-20 -mx-3 border-t border-white/[0.06] bg-ink-950/95 px-3 pb-[max(12px,env(safe-area-inset-bottom))] pt-3 backdrop-blur sm:-mx-6 sm:px-6">
        <Composer fieldId={d.field.id} onPending={setPending} onAnswered={onAnswered} showSuggestions={turns.length < 3} />
      </div>
    </div>
  )
}

export default function FieldDiary() {
  const { id } = useParams()
  const navigate = useNavigate()
  const { t, lang, cropName } = useLang()
  const { user, call, setOpen } = useAuth()
  const [d, setD] = useState(null)
  const [err, setErr] = useState(null)
  const [crops, setCrops] = useState({})
  const [resow, setResow] = useState(false)
  const [params, setParams] = useSearchParams()
  const tab = params.get('tab') === 'ask' ? 'ask' : 'crop'
  const setTab = (v) => setParams(v === 'ask' ? { tab: 'ask' } : {}, { replace: true })
  const load = useCallback(() => {
    if (!user) return
    call(`/fields/${id}`).then((x) => { setD(x); setResow(false) }).catch((x) => setErr(x.message))
  }, [id, user, call])
  useEffect(load, [load])
  useEffect(() => { fetch('/api/knowledge').then((r) => r.json()).then((k) => setCrops(k.crops)) }, [])

  const pl = d?.planting
  const crop = pl && crops[pl.crop]
  const total = pl?.season_days
  const progress = pl && total ? Math.min(1, Math.max(0, pl.days_since_sowing / total)) : 0

  return (
    <main className="min-h-[100svh] bg-ink-950">
      <header className="sticky top-0 z-30 flex items-center justify-between gap-2 border-b border-white/[0.06] bg-ink-950/80 px-3 py-3 backdrop-blur sm:px-6">
        <div className="flex items-center gap-3">
          <Link to="/" className="chip hover:border-white/25"><ArrowLeft size={13} /> {t('backToMap')}</Link>
          <div className="hidden sm:block"><Logo /></div>
        </div>
        <div className="flex items-center gap-2"><LangSwitch compact /><AccountButton /></div>
      </header>

      <div className="mx-auto max-w-[760px] space-y-3 px-3 py-4 sm:px-6 sm:py-6" lang={lang}>
        {!user && <Card><p className="text-[15px] text-bone/70">{t('diaryLogin')}</p><button onClick={() => setOpen(true)} className="btn-primary mt-3 px-5 py-2.5">{t('login')}</button></Card>}
        {user && err && <Card><p className="text-ember">{err}</p></Card>}
        {user && !d && !err && <Loader2 className="mx-auto mt-10 animate-spin text-leaf" />}

        {d && (
          <>
            <div className={`px-1 ${pl && !resow && tab === 'ask' ? 'hidden sm:block' : ''}`}>
              <div className="kicker flex items-center gap-1.5"><MapPin size={11} className="text-leaf" />{t('cropDiary')}</div>
              <h1 className="mt-1 text-[24px] font-medium tracking-tight sm:text-[28px]">{d.field.name}</h1>
              <div className="num text-[12px] text-bone/45">{[d.field.village, d.field.district].filter(Boolean).join(', ')}{d.field.area_acre ? ` · ${d.field.area_acre.toFixed(2)} ${t('acres')}` : ''}</div>
            </div>

            {(!pl || resow) && <Card icon={Sprout} kicker={t('cropDiary')}><StartDiary fid={d.field.id} crops={crops} onDone={load} /></Card>}

            {pl && !resow && crop && (
              <div className="sticky top-[57px] z-20 -mx-1 flex gap-1 rounded-full border border-white/10 bg-ink-950/90 p-1 backdrop-blur">
                {[['crop', t('tabCrop'), Sprout], ['ask', t('tabAsk'), MessageCircleQuestion]].map(([v, label, Icon]) => (
                  <button key={v} onClick={() => setTab(v)} aria-pressed={tab === v}
                    className={`flex flex-1 items-center justify-center gap-2 rounded-full py-2.5 text-[14.5px] transition ${tab === v ? 'bg-leaf font-semibold text-ink-950' : 'text-bone/65 hover:text-bone'}`}>
                    <Icon size={15} /> {label}{v === 'ask' && d.questions.length > 0 ? ` · ${d.questions.length}` : ''}
                  </button>
                ))}
              </div>
            )}

            {pl && !resow && crop && tab === 'ask' && (
              <>
                <Chat d={d} crop={crop} pl={pl} onAnswered={load} />
              </>
            )}

            {pl && !resow && crop && tab === 'crop' && (
              <>
                <motion.section initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }}
                  className="rounded-3xl border border-white/10 p-4 sm:p-6"
                  style={{ background: `radial-gradient(120% 90% at 0% 0%, ${crop.color}2e, transparent 60%), rgba(255,255,255,.03)` }}>
                  <div className="flex items-center gap-4">
                    <CropIcon crop={crop} size={54} />
                    <div className="min-w-0 flex-1">
                      <div className={`${lang === 'en' ? 'display' : 'font-semibold'} text-[34px] leading-none`}>{cropName({ ...crop, name: crop.en })}</div>
                      <div className="mt-1.5 text-[13px] text-bone/60">{t('sownOn')} {shortDate(pl.sown_on, lang, true)}</div>
                    </div>
                    <button onClick={() => setResow(true)} className="chip shrink-0 hover:border-white/25"><Sprout size={12} /> {t('newSowing')}</button>
                  </div>
                  <div className="mt-5 grid grid-cols-3 gap-2">
                    <div className="rounded-2xl border border-white/[0.08] bg-ink-900/50 p-3">
                      <div className="text-[11.5px] text-bone/50">{t('dayN')}</div>
                      <div className="num text-[26px] leading-tight text-bone">{Math.max(0, pl.days_since_sowing)}</div>
                      <div className="text-[11px] text-bone/45">{t('sinceSowing')}</div>
                    </div>
                    <div className="col-span-2 rounded-2xl border border-white/[0.08] bg-ink-900/50 p-3">
                      <div className="text-[11.5px] text-bone/50">{t('stage')}</div>
                      <div className="text-[17px] leading-tight text-leaf">{t(`st_${pl.stage.split(' ')[0]}`)}</div>
                      {total && (
                        <>
                          <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-white/10"><div className="h-full rounded-full bg-leaf" style={{ width: `${progress * 100}%` }} /></div>
                          <div className="num mt-1 text-[11px] text-bone/45">{Math.max(0, total - pl.days_since_sowing)} {t('daysToHarvest')}</div>
                        </>
                      )}
                    </div>
                  </div>
                </motion.section>

                <AlertsBanner alerts={pl.alerts} />

                <button onClick={() => setTab('ask')} className="flex w-full items-center gap-3 rounded-3xl border border-leaf/25 bg-leaf/[0.06] p-4 text-left hover:bg-leaf/[0.1]">
                  <MessageCircleQuestion size={22} className="shrink-0 text-leaf" />
                  <span className="flex-1"><span className="block text-[16px] text-bone">{t('askTitle')}</span><span className="text-[12.5px] text-bone/55">{t('askHint')}</span></span>
                  <Mic size={18} className="text-leaf" />
                </button>

                {pl.calendar && <Card icon={CalendarDays} kicker={t('seasonPlan')} i={2}><Plan cal={pl.calendar} /></Card>}
              </>
            )}

            {tab === 'crop' && d.analyses.length > 0 && (
              <Card icon={Wheat} kicker={t('pastAdvice')} i={4}>
                <ul className="space-y-1.5">
                  {d.analyses.map((a) => (
                    <li key={a.id} className="flex items-center gap-3 text-[13.5px]">
                      <CropIcon crop={crops[a.top_crop]} size={18} />
                      <span className="flex-1">{crops[a.top_crop] ? cropName({ ...crops[a.top_crop], name: crops[a.top_crop].en }) : a.top_crop} <span className="text-bone/40">· {t(a.season)}</span></span>
                      <span className="num text-[11px] text-bone/40">{shortDate(new Date(a.created * 1000), lang, true)}</span>
                    </li>
                  ))}
                </ul>
              </Card>
            )}
          </>
        )}
      </div>
      <AccountDrawer onOpenField={(f) => navigate(`/field/${f.id}`)} />
    </main>
  )
}
