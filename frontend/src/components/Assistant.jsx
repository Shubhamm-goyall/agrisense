/* Kisan Sahayak chat pieces: the voice-first composer, the answer bubble and the shared voice player.
   Built for farmers who listen more than they read: one big mic button, the answer spoken back, simple words first
   and the technical detail folded away for the KVK officer. */
import { AnimatePresence, motion } from 'framer-motion'
import {
  AlertTriangle, BookOpen, Camera, CheckCircle2, ChevronDown, Loader2, Mic, MicOff, Pause, Play, Send, Sparkles, Sprout,
  Stethoscope, X, XCircle,
} from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { useAuth } from '../lib/auth.jsx'
import { speak, useLang } from '../lib/i18n.jsx'

const MAX_SECONDS = 90

/* ------------------------------------------------------------ voice player (one voice at a time on the page) */
let current = null
const listeners = new Set()
const notify = () => listeners.forEach((f) => f(current?.id ?? null))
export function stopVoice() {
  if (current?.audio) { current.audio.pause(); current.audio.src = '' }
  window.speechSynthesis?.cancel()
  current = null
  notify()
}
/** Read an answer aloud: the ElevenLabs clip from the server (speech_url), else the browser's own voice. */
export function playAnswer(a, lang) {
  stopVoice()
  const id = a.id ?? a.answer
  const text = a.spoken || a.answer
  const done = () => { if (current?.id === id) { current = null; notify() } }
  const fallback = () => { current = null; if (speak(text, a.language || lang, done)) current = { id }; notify() }
  if (a.speech_url) {
    const audio = new Audio(a.speech_url)
    current = { id, audio }
    audio.onended = done
    audio.onerror = fallback
    audio.play().catch(fallback)
  } else if (speak(text, a.language || lang, done)) {
    current = { id }
  }
  notify()
}
function usePlaying(id) {
  const [now, setNow] = useState(current?.id ?? null)
  useEffect(() => { listeners.add(setNow); return () => listeners.delete(setNow) }, [])
  return now != null && now === id
}

let healthPromise
export function useAssistantOn() {
  const [on, setOn] = useState(null)
  useEffect(() => {
    healthPromise ||= fetch('/api/health').then((r) => r.json()).catch(() => ({}))
    healthPromise.then((h) => setOn(!!h.assistant))
  }, [])
  return on
}

/** Shrink a phone photo (often 4-12 MB) to ~1280 px JPEG before upload: faster on rural data, fewer tokens. */
async function downscale(file, max = 1280) {
  try {
    const bmp = await createImageBitmap(file)
    const k = Math.min(1, max / Math.max(bmp.width, bmp.height))
    const c = document.createElement('canvas')
    c.width = Math.round(bmp.width * k); c.height = Math.round(bmp.height * k)
    c.getContext('2d').drawImage(bmp, 0, 0, c.width, c.height)
    return await new Promise((res) => c.toBlob((b) => res(b || file), 'image/jpeg', 0.82))
  } catch {
    return file
  }
}

function useRecorder(onDone) {
  const [rec, setRec] = useState(null)
  const [secs, setSecs] = useState(0)
  const [error, setError] = useState(null)
  const mr = useRef(null)
  const cancelled = useRef(false)
  useEffect(() => {
    if (!rec) return
    const id = setInterval(() => {
      const s = Math.round((Date.now() - rec.started) / 1000)
      setSecs(s)
      if (s >= MAX_SECONDS) stop()
    }, 250)
    return () => clearInterval(id)
  }, [rec]) // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => () => mr.current?.stream.getTracks().forEach((t) => t.stop()), [])

  const start = async () => {
    setError(null); stopVoice()
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } })
      const type = ['audio/webm;codecs=opus', 'audio/mp4', 'audio/ogg;codecs=opus'].find((m) => window.MediaRecorder?.isTypeSupported?.(m))
      const r = new MediaRecorder(stream, type ? { mimeType: type, audioBitsPerSecond: 32000 } : undefined)
      const chunks = []
      cancelled.current = false
      r.ondataavailable = (e) => e.data.size && chunks.push(e.data)
      r.onstop = () => {
        stream.getTracks().forEach((t) => t.stop())
        const blob = new Blob(chunks, { type: r.mimeType || type || 'audio/webm' })
        if (cancelled.current) return
        // a tap that records nothing used to vanish without a word: say so instead
        if (blob.size > 800) onDone(blob)
        else setError('micShort')
      }
      r.start()
      mr.current = r
      setSecs(0)
      setRec({ started: Date.now() })
    } catch {
      setError('micDenied')
    }
  }
  const stop = (cancel = false) => {
    cancelled.current = cancel
    if (mr.current?.state === 'recording') mr.current.stop()
    setRec(null)
  }
  return { recording: !!rec, secs, start, stop, error }
}

const SUGGEST = {
  hi: ['पत्ते पीले हो रहे हैं, क्या करूं?', 'अगला पानी कब लगाऊं?', 'अब कौन सी खाद डालूं?', 'फसल में कीड़े दिख रहे हैं', 'घास-फूस के लिए कौन सी दवा?'],
  pa: ['ਪੱਤੇ ਪੀਲੇ ਹੋ ਰਹੇ ਹਨ, ਕੀ ਕਰਾਂ?', 'ਅਗਲਾ ਪਾਣੀ ਕਦੋਂ ਲਾਵਾਂ?', 'ਹੁਣ ਕਿਹੜੀ ਖਾਦ ਪਾਵਾਂ?', 'ਫ਼ਸਲ ਵਿੱਚ ਕੀੜੇ ਦਿਸ ਰਹੇ ਹਨ', 'ਨਦੀਨਾਂ ਲਈ ਕਿਹੜੀ ਦਵਾਈ?'],
  en: ['Leaves are turning yellow, what should I do?', 'When should I give the next irrigation?', 'Which fertiliser now?', 'I see insects on the crop', 'Which spray for weeds?'],
}

/* ------------------------------------------------------------ composer: tap the mic, speak, tap again = sent */
export function Composer({ fieldId, onPending, onAnswered, showSuggestions }) {
  const { t, lang } = useLang()
  const { token } = useAuth()
  const on = useAssistantOn()
  const [text, setText] = useState('')
  const [photo, setPhoto] = useState(null) // { blob, url }
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState(null)
  const fileRef = useRef(null)
  const send = async ({ q = text, audio = null } = {}) => {
    if (busy || (!q.trim() && !audio && !photo)) return
    setBusy(true); setErr(null)
    const sentPhoto = photo
    onPending?.({ text: q.trim(), voice: !!audio, photo: photo?.url })
    setText(''); setPhoto(null) // the question moves into the chat right away
    const fd = new FormData()
    fd.append('lang', lang)
    fd.append('field_id', fieldId)
    if (q.trim()) fd.append('question', q.trim())
    if (audio) fd.append('audio', audio, `question.${audio.type.includes('mp4') ? 'm4a' : audio.type.includes('ogg') ? 'ogg' : 'webm'}`)
    if (sentPhoto) fd.append('image', sentPhoto.blob, 'crop.jpg')
    try {
      const res = await fetch('/api/ask', { method: 'POST', body: fd, headers: token ? { authorization: `Bearer ${token}` } : {} })
      const data = await res.json().catch(() => ({}))
      if (!res.ok) throw new Error(data.error || `(${res.status})`)
      if (data.speak) playAnswer(data, lang) // asked by voice -> answered by voice (the text stays on screen)
      onAnswered?.(data)
    } catch (x) {
      setErr(x.message)
      setText(q); setPhoto(sentPhoto) // keep what they asked so they can retry
    } finally {
      setBusy(false)
      onPending?.(null)
    }
  }
  const mic = useRecorder((blob) => send({ q: text, audio: blob }))
  const pickPhoto = async (e) => {
    const f = e.target.files?.[0]
    e.target.value = ''
    if (f) { const blob = await downscale(f); setPhoto({ blob, url: URL.createObjectURL(blob) }) }
  }

  if (on === false) return <p className="p-2 text-[13.5px] text-bone/55">{t('askOff')}</p>
  const typed = text.trim() || photo

  return (
    <div className="space-y-2.5">
      {showSuggestions && !busy && !mic.recording && (
        <div className="-mx-1 flex gap-1.5 overflow-x-auto px-1 pb-0.5 [scrollbar-width:none] [&::-webkit-scrollbar]:hidden">
          {(SUGGEST[lang] || SUGGEST.en).map((s) => (
            <button key={s} onClick={() => send({ q: s })} className="shrink-0 rounded-full border border-leaf/25 bg-leaf/[0.06] px-3.5 py-2 text-[13.5px] text-bone/85 hover:border-leaf/50 hover:bg-leaf/[0.12]">{s}</button>
          ))}
        </div>
      )}
      {photo && (
        <div className="flex items-center gap-2 px-1">
          <span className="relative">
            <img src={photo.url} alt="" className="h-16 w-16 rounded-xl object-cover ring-1 ring-white/15" />
            <button aria-label="remove photo" onClick={() => setPhoto(null)} className="absolute -right-1.5 -top-1.5 rounded-full bg-ink-900 p-0.5 ring-1 ring-white/20"><X size={12} /></button>
          </span>
          <span className="text-[12.5px] text-bone/55">{t('photoHint')}</span>
        </div>
      )}

      <AnimatePresence mode="wait" initial={false}>
        {mic.recording ? (
          <motion.div key="rec" initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }}
            className="flex items-center gap-3 rounded-full border border-ember/40 bg-ember/10 py-2 pl-3 pr-2">
            <button onClick={() => mic.stop(true)} aria-label={t('cancel')} className="rounded-full p-2 text-bone/60 hover:bg-white/5 hover:text-bone"><X size={20} /></button>
            <span className="h-2.5 w-2.5 animate-pulse rounded-full bg-ember" />
            <span className="num text-[15px] text-bone">{String(Math.floor(mic.secs / 60)).padStart(1, '0')}:{String(mic.secs % 60).padStart(2, '0')}</span>
            <span className="flex flex-1 items-center justify-center gap-[3px]" aria-hidden>
              {Array.from({ length: 22 }).map((_, i) => (
                <motion.span key={i} className="w-[3px] rounded-full bg-ember/80"
                  animate={{ height: [6, 8 + ((i * 7) % 18), 6] }} transition={{ duration: 0.7 + (i % 5) * 0.12, repeat: Infinity, ease: 'easeInOut' }} />
              ))}
            </span>
            <span className="hidden text-[13px] text-bone/60 sm:inline">{t('tapToSend')}</span>
            <button onClick={() => mic.stop()} aria-label={t('askSend')} className="flex h-14 w-14 items-center justify-center rounded-full bg-leaf text-ink-950 shadow-lg shadow-leaf/20">
              <Send size={22} />
            </button>
          </motion.div>
        ) : (
          <motion.div key="idle" initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }}
            className="flex items-end gap-2 rounded-[28px] border border-white/12 bg-white/[0.05] p-2 focus-within:border-leaf/40">
            <button onClick={() => fileRef.current?.click()} disabled={busy} aria-label={t('addPhoto')}
              className="flex h-12 w-12 shrink-0 items-center justify-center rounded-full text-bone/70 hover:bg-white/[0.06] hover:text-bone"><Camera size={22} /></button>
            <input ref={fileRef} type="file" accept="image/*" capture="environment" className="hidden" onChange={pickPhoto} />
            <textarea value={text} onChange={(e) => setText(e.target.value)} rows={1} maxLength={1500} placeholder={t('askPlaceholderShort')} disabled={busy}
              onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); send() } }}
              onInput={(e) => { e.target.style.height = 'auto'; e.target.style.height = `${Math.min(e.target.scrollHeight, 120)}px` }}
              className="min-h-[48px] flex-1 resize-none bg-transparent px-1 py-3 text-[16px] leading-snug outline-none placeholder:text-bone/40" />
            {busy ? (
              <span className="flex h-14 w-14 shrink-0 items-center justify-center rounded-full bg-white/[0.06]"><Loader2 size={22} className="animate-spin text-leaf" /></span>
            ) : typed ? (
              <button onClick={() => send()} aria-label={t('askSend')} className="flex h-14 w-14 shrink-0 items-center justify-center rounded-full bg-leaf text-ink-950 shadow-lg shadow-leaf/20"><Send size={22} /></button>
            ) : (
              <button onClick={mic.start} aria-label={t('tapSpeak')} className="relative flex h-14 w-14 shrink-0 items-center justify-center rounded-full bg-leaf text-ink-950 shadow-lg shadow-leaf/25">
                <span className="absolute inset-0 animate-ping rounded-full bg-leaf/30 [animation-duration:2.4s]" />
                <Mic size={26} className="relative" />
              </button>
            )}
          </motion.div>
        )}
      </AnimatePresence>
      {!mic.recording && !busy && <p className="px-3 text-center text-[12px] text-bone/45">{t('micHint')}</p>}
      {mic.error && <p className="flex items-center justify-center gap-1.5 text-[12.5px] text-wheat"><MicOff size={13} /> {t(mic.error)}</p>}
      {err && <div className="flex gap-2 rounded-2xl border border-ember/30 bg-ember/10 p-3 text-[13.5px] text-ember"><XCircle size={16} className="mt-0.5 shrink-0" />{err}</div>}
    </div>
  )
}

export function Avatar({ size = 34 }) {
  return (
    <span className="flex shrink-0 items-center justify-center rounded-full bg-gradient-to-br from-leaf to-[#7fb13a] text-ink-950 shadow-md shadow-leaf/15" style={{ width: size, height: size }}>
      <Sprout size={size * 0.55} />
    </span>
  )
}

/** "Thinking" bubble while Gemini works. */
export function Thinking() {
  const { t } = useLang()
  return (
    <div className="flex items-end gap-2.5">
      <Avatar />
      <div className="rounded-3xl rounded-bl-md border border-white/10 bg-white/[0.04] px-4 py-3">
        <div className="flex items-center gap-1.5">
          {[0, 1, 2].map((i) => <motion.span key={i} className="h-2 w-2 rounded-full bg-leaf" animate={{ opacity: [0.25, 1, 0.25], y: [0, -3, 0] }} transition={{ duration: 1, repeat: Infinity, delay: i * 0.18 }} />)}
        </div>
        <div className="mt-1.5 text-[12.5px] text-bone/55">{t('thinking')}</div>
      </div>
    </div>
  )
}

/* ------------------------------------------------------------ answer bubble: simple first, details folded */
export function AnswerCard({ a, latest = true }) {
  const { t, lang } = useLang()
  const talking = usePlaying(a.id ?? a.answer)
  const [more, setMore] = useState(false)
  const say = () => (talking ? stopVoice() : playAnswer(a, lang))
  const urg = { high: 'bg-ember/15 text-ember ring-ember/30', medium: 'bg-wheat/15 text-wheat ring-wheat/30', low: 'bg-leaf/10 text-leaf ring-leaf/25' }
  return (
    <div className="flex items-start gap-2.5">
      <Avatar />
      <motion.div initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }}
        className="min-w-0 flex-1 space-y-3.5 rounded-3xl rounded-tl-md border border-white/10 bg-white/[0.04] p-4 sm:p-5">
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-[13px] font-medium text-leaf">{t('assistantName')}</span>
          {a.urgency && <span className={`rounded-full px-2.5 py-0.5 text-[12px] ring-1 ${urg[a.urgency] || ''}`}>{t(`urg_${a.urgency}`)}</span>}
          <button onClick={say} className={`ml-auto flex items-center gap-2 rounded-full py-1.5 pl-1.5 pr-3.5 text-[14px] font-medium transition ${talking ? 'bg-leaf text-ink-950' : 'bg-leaf/15 text-leaf hover:bg-leaf/25'}`}>
            <span className={`flex h-7 w-7 items-center justify-center rounded-full ${talking ? 'bg-ink-950/15' : 'bg-leaf text-ink-950'}`}>
              {talking ? <Pause size={14} /> : <Play size={14} className="translate-x-[1px]" />}
            </span>
            {talking ? t('stop') : t('listen')}
            {talking && <span className="flex items-end gap-[2px]" aria-hidden>{[0, 1, 2, 3].map((i) => <motion.span key={i} className="w-[2.5px] rounded-full bg-ink-950/70" animate={{ height: [4, 12, 4] }} transition={{ duration: 0.6, repeat: Infinity, delay: i * 0.12 }} />)}</span>}
          </button>
        </div>

        <p className={`${latest ? 'text-[17px]' : 'text-[15.5px]'} leading-relaxed text-bone`}>{a.answer}</p>

        {a.do_now?.length > 0 && (
          <div className="rounded-2xl bg-leaf/[0.07] p-3.5 ring-1 ring-leaf/15">
            <div className="mb-2 flex items-center gap-1.5 text-[13.5px] font-medium text-leaf"><CheckCircle2 size={15} /> {t('doNow')}</div>
            <ol className="space-y-2">
              {a.do_now.map((d, i) => (
                <li key={i} className="flex gap-3 text-[15.5px] leading-snug text-bone/95">
                  <span className="num flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-leaf text-[12.5px] font-semibold text-ink-950">{i + 1}</span>{d}
                </li>
              ))}
            </ol>
          </div>
        )}
        {a.avoid?.length > 0 && (
          <div className="rounded-2xl bg-ember/[0.06] p-3.5 ring-1 ring-ember/15">
            <div className="mb-2 flex items-center gap-1.5 text-[13.5px] font-medium text-ember/90"><AlertTriangle size={15} /> {t('avoidThis')}</div>
            <ul className="space-y-1.5">
              {a.avoid.map((d, i) => <li key={i} className="flex gap-2.5 text-[15px] leading-snug text-bone/85"><XCircle size={16} className="mt-0.5 shrink-0 text-ember/70" />{d}</li>)}
            </ul>
          </div>
        )}
        {a.see_expert && (
          <div className="flex gap-2.5 rounded-2xl bg-sky/[0.07] p-3.5 text-[14.5px] text-sky ring-1 ring-sky/20">
            <Stethoscope size={17} className="mt-0.5 shrink-0" />{t('seeExpert')}
          </div>
        )}

        <button onClick={() => setMore(!more)} className="flex items-center gap-1.5 text-[13px] text-bone/50 hover:text-bone">
          <ChevronDown size={14} className={`transition ${more ? 'rotate-180' : ''}`} /> {t('moreDetails')}
        </button>
        <AnimatePresence initial={false}>
          {more && (
            <motion.div initial={{ height: 0, opacity: 0 }} animate={{ height: 'auto', opacity: 1 }} exit={{ height: 0, opacity: 0 }} className="space-y-3 overflow-hidden">
              {a.likely_causes?.length > 0 && (
                <div>
                  <div className="mb-1.5 text-[12.5px] text-bone/50">{t('likelyCause')}</div>
                  <ul className="space-y-1">
                    {a.likely_causes.map((c, i) => (
                      <li key={i} className="flex items-baseline gap-2 text-[14px] text-bone/85">
                        <span className={`h-1.5 w-1.5 shrink-0 translate-y-[-2px] rounded-full ${c.confidence === 'high' ? 'bg-ember' : c.confidence === 'medium' ? 'bg-wheat' : 'bg-bone/40'}`} />
                        <span>{c.cause} <span className="text-[12px] text-bone/45">· {t(`conf_${c.confidence}`)}</span></span>
                      </li>
                    ))}
                  </ul>
                </div>
              )}
              {a.technical_note && (
                <div className="rounded-xl border border-white/[0.08] bg-ink-900/60 p-3">
                  <div className="mb-1 text-[12px] text-bone/50">{t('forKvk')}</div>
                  <p className="text-[13px] leading-relaxed text-bone/70">{a.technical_note}</p>
                </div>
              )}
              <div className="flex flex-wrap gap-1.5">
                {(a.sources || []).slice(0, 5).map((s, i) => (
                  <span key={i} className="chip text-[11px] text-bone/55" title={s.ref}>
                    {s.kind === 'PAU' ? <BookOpen size={11} /> : s.kind === 'field data' ? <CheckCircle2 size={11} /> : <Sparkles size={11} />}
                    {t(`src_${s.kind}`)}{s.kind === 'PAU' ? ` · ${s.ref.replace(/^PAU\s*/, '')}` : ''}
                  </span>
                ))}
              </div>
              <p className="flex gap-1.5 text-[11.5px] leading-relaxed text-bone/40"><AlertTriangle size={12} className="mt-0.5 shrink-0" />{t('aiNote')}</p>
            </motion.div>
          )}
        </AnimatePresence>
      </motion.div>
    </div>
  )
}
