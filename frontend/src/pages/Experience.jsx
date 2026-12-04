import turfArea from '@turf/area'
import turfBbox from '@turf/bbox'
import { AnimatePresence, motion } from 'framer-motion'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import AnalysisFeed from '../components/AnalysisFeed.jsx'
import Hero from '../components/Hero.jsx'
import MapStage from '../components/MapStage.jsx'
import Results from '../components/Results.jsx'
import Toolbar from '../components/Toolbar.jsx'
import AccountDrawer from '../components/Account.jsx'
import TopBar from '../components/TopBar.jsx'
import { analyzeField, plan, prefill } from '../lib/api.js'
import { currentSeason } from '../lib/agro.js'
import { getRegion } from '../lib/region.js'
import { useLang } from '../lib/i18n.jsx'

// A real field block west of Ludhiana (traced on Esri imagery), used for one-click demos
export const DEMO_FIELD = [
  [75.701093, 30.80102], [75.702632, 30.80102], [75.702632, 30.799794], [75.701093, 30.800102],
]
const PUNJAB = { center: [75.62, 30.86], zoom: 9.2 }

export default function Experience() {
  const stage = useRef(null)
  const abort = useRef(null)
  const [phase, setPhase] = useState('intro') // intro | explore | draw | analyzing | results
  const [vertices, setVertices] = useState([])
  const [closed, setClosed] = useState(false)
  const [events, setEvents] = useState({})
  const [season, setSeason] = useState(currentSeason())
  const [irrigation, setIrrigation] = useState('assured')
  const [objective, setObjective] = useState('balanced')
  const [busy, setBusy] = useState(false)
  const [savedFieldId, setSavedFieldId] = useState(null)
  const [rec, setRec] = useState(null)
  const [hud, setHud] = useState(null)
  const [error, setError] = useState(null)
  const [auto, setAuto] = useState(null) // what was filled in automatically for this field
  const [notice, setNotice] = useState(null) // short message: outside Punjab, location errors …
  const { t } = useLang()
  useEffect(() => {
    if (!notice) return
    const id = setTimeout(() => setNotice(null), 6000)
    return () => clearTimeout(id)
  }, [notice])

  // Lock the map to Punjab once the camera has arrived from the globe
  const locked = useRef(false)
  const lockSoon = () => {
    if (locked.current) return
    locked.current = true
    getRegion().then((reg) => {
      const m = stage.current.map
      const go = () => stage.current.lockTo(reg)
      if (m.isMoving()) m.once('moveend', go); else go()
    })
  }
  const touched = useRef({})

  const geometry = useMemo(() => (closed && vertices.length >= 3
    ? { type: 'Polygon', coordinates: [[...vertices, vertices[0]]] } : null), [closed, vertices])

  const area = useMemo(() => {
    if (vertices.length < 3) return null
    const m2 = turfArea({ type: 'Polygon', coordinates: [[...vertices, vertices[0]]] })
    return { m2, ha: m2 / 1e4, acre: m2 / 4046.8564, kanal: (m2 / 4046.8564) * 8 }
  }, [vertices])

  // Fill the farmer's inputs automatically as soon as the field is outlined (they can still change them)
  useEffect(() => {
    if (!geometry) { setAuto(null); return }
    const ring = geometry.coordinates[0].slice(0, -1)
    const lon = ring.reduce((s, v) => s + v[0], 0) / ring.length
    const lat = ring.reduce((s, v) => s + v[1], 0) / ring.length
    let live = true
    setAuto({ loading: true })
    prefill(lat, lon).then((r) => {
      if (!live) return
      if (!touched.current.season && r.season) setSeason(r.season)
      if (!touched.current.irrigation && r.irrigation) setIrrigation(r.irrigation)
      setAuto(r)
    }).catch(() => live && setAuto(null))
    return () => { live = false }
  }, [geometry])

  const begin = () => {
    setPhase('explore')
    stage.current.flyTo({ ...PUNJAB, duration: 5200, curve: 1.5, pitch: 0, bearing: 0 })
    lockSoon()
  }

  // A searched place or the farmer's GPS position: only inside Punjab
  const goTo = (p) => {
    if (!stage.current.inRegion(p.lon, p.lat)) { setNotice({ key: 'outsidePunjab', tone: 'warn' }); return }
    stage.current.flyTo({ center: [p.lon, p.lat], zoom: p.mine ? 17.2 : p.bbox ? 15.5 : 16.5, duration: 3800, pitch: 0, ...sheetPad(0.4) })
    if (p.mine) setNotice({ key: 'locFound', tone: 'ok' })
    if (phase === 'explore') setPhase('draw')
    lockSoon()
  }

  const startDrawing = () => {
    touched.current = {}
    setSavedFieldId(null)
    stage.current.stopSpin()
    setVertices([]); setClosed(false); setEvents({}); setRec(null); setError(null)
    stage.current.setOverlay(null)
    setPhase('draw')
  }

  const useDemo = () => {
    stage.current.stopSpin()
    setEvents({}); setRec(null); setError(null)
    stage.current.setOverlay(null)
    setVertices(DEMO_FIELD); setClosed(true); setPhase('draw')
    lockSoon()
    const b = turfBbox({ type: 'Polygon', coordinates: [[...DEMO_FIELD, DEMO_FIELD[0]]] })
    stage.current.flyTo({ center: [(b[0] + b[2]) / 2, (b[1] + b[3]) / 2], zoom: 16.6, duration: 4200, pitch: 30, bearing: -8, ...sheetPad() })
  }

  const run = useCallback(async () => {
    if (!geometry) return
    abort.current?.abort()
    const ctl = new AbortController()
    abort.current = ctl
    setPhase('analyzing'); setEvents({}); setRec(null); setError(null)
    const b = turfBbox(geometry)
    stage.current.fitField(b, padFor('analyzing'))
    try {
      await analyzeField({ geometry, season, irrigation, objective }, (ev) => {
        setEvents((prev) => ({ ...prev, [ev.stage]: ev }))
        if (ev.stage === 'satellite' && ev.status === 'done' && ev.data?.available) {
          stage.current.setOverlay(ev.data.image, ev.data.corners)
        }
        if (ev.stage === 'model' && ev.status === 'done') {
          setRec(ev.data)
          setTimeout(() => { setPhase('results'); stage.current.fitField(b, padFor('results')) }, 900)
        }
        if (ev.stage === 'model' && ev.status === 'error') setError(ev.data?.message)
        if (ev.stage === 'field' && ev.status === 'error') setError(ev.data?.message)
      }, ctl.signal)
    } catch (e) {
      if (e.name !== 'AbortError') setError(e.message)
    }
  }, [geometry, season, irrigation, objective])

  // Re-plan when the farmer switches season, water source or goal (soil/climate are cached server-side)
  const replan = useCallback(async (next) => {
    const f = events.field?.data
    if (!f) return
    setBusy(true)
    try {
      const r = await plan({ lat: f.centroid[1], lon: f.centroid[0], place: events.place?.data,
        season, irrigation, objective, ...next })
      setRec(r)
    } finally { setBusy(false) }
  }, [events, season, irrigation, objective])

  const changeSeason = (s) => { setSeason(s); if (phase === 'results') replan({ season: s }) }
  const changeIrrigation = (i) => { setIrrigation(i); if (phase === 'results') replan({ irrigation: i }) }
  const changeObjective = (o) => { setObjective(o); if (phase === 'results') replan({ objective: o }) }

  const openSaved = (f) => {
    const ring = f.geometry.coordinates[0].slice(0, -1)
    stage.current.stopSpin()
    stage.current.setOverlay(null)
    setEvents({}); setRec(null); setError(null)
    setVertices(ring); setClosed(true); setSavedFieldId(f.id); setPhase('draw')
    const b = turfBbox(f.geometry)
    stage.current.flyTo({ center: [(b[0] + b[2]) / 2, (b[1] + b[3]) / 2], zoom: 16.4, duration: 3600, pitch: 30, ...sheetPad() })
    lockSoon()
  }

  const reset = () => {
    setSavedFieldId(null)
    abort.current?.abort()
    stage.current.setOverlay(null)
    setVertices([]); setClosed(false); setEvents({}); setRec(null); setError(null)
    setPhase('draw')
  }

  useEffect(() => {
    const onKey = (e) => {
      if (phase !== 'draw') return
      if (e.key === 'Enter' && vertices.length >= 3) setClosed(true)
      if ((e.key === 'Backspace' || e.key === 'z') && !closed) setVertices((v) => v.slice(0, -1))
      if (e.key === 'Escape') { setVertices([]); setClosed(false) }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [phase, vertices, closed])

  return (
    <main className="relative h-[100dvh] w-full overflow-clip bg-ink-950">
      <MapStage
        ref={stage}
        drawing={phase === 'draw' || phase === 'analyzing' || phase === 'results'}
        vertices={vertices}
        closed={closed}
        analyzing={phase === 'analyzing'}
        onAddVertex={(v) => {
          if (stage.current.map.getZoom() < 13) { setNotice({ key: 'zoomIn', tone: 'warn' }); return }
          setVertices((vs) => [...vs, v])
        }}
        onClose={() => { if (area && area.acre > 200) { setNotice({ key: 'tooBig', tone: 'warn' }); return } setClosed(true) }}
        onMove={setHud}
        onUserInteract={() => phase === 'intro' && null}
        onOutside={() => setNotice({ key: 'outsidePunjab', tone: 'warn' })}
      />
      <AnimatePresence>
        {notice && (
          <motion.div key={notice.key} initial={{ opacity: 0, y: -12 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -12 }}
            className={`absolute left-1/2 top-20 z-40 max-w-[92vw] -translate-x-1/2 rounded-2xl border px-5 py-3 text-[15px] shadow-xl backdrop-blur-md ${notice.tone === 'ok' ? 'border-leaf/40 bg-ink-900/90 text-leaf' : 'border-wheat/40 bg-ink-900/90 text-wheat'}`}
            role="status" onClick={() => setNotice(null)}>
            {t(notice.key)}
          </motion.div>
        )}
      </AnimatePresence>
      <div className={`pointer-events-none absolute inset-0 vignette transition-opacity duration-[1500ms] ${phase === 'intro' ? 'opacity-100' : 'opacity-40'}`} />

      <TopBar hud={hud} phase={phase} />
      <AccountDrawer onOpenField={(f) => { if (phase === 'intro') setPhase('explore'); openSaved(f) }} />

      <AnimatePresence mode="wait">
        {phase === 'intro' && <Hero key="hero" onStart={begin} />}
      </AnimatePresence>

      <AnimatePresence>
        {(phase === 'explore' || phase === 'draw') && (
          <Toolbar
            key="toolbar"
            phase={phase}
            vertices={vertices}
            closed={closed}
            area={area}
            season={season}
            irrigation={irrigation}
            onSeason={(v) => { touched.current.season = true; setSeason(v) }}
            onIrrigation={(v) => { touched.current.irrigation = true; setIrrigation(v) }}
            auto={auto}
            objective={objective}
            onObjective={setObjective}
            onDraw={startDrawing}
            onDemo={useDemo}
            onUndo={() => setVertices((v) => v.slice(0, -1))}
            onClear={() => { setVertices([]); setClosed(false) }}
            onFinish={() => {
              if (area && area.acre > 200) { setNotice({ key: 'tooBig', tone: 'warn' }); return }
              setClosed(true)
            }}
            onAnalyze={run}
            onPlace={goTo}
            onNotice={(key) => setNotice({ key, tone: 'warn' })}
          />
        )}
      </AnimatePresence>

      <AnimatePresence>
        {phase === 'analyzing' && <AnalysisFeed key="feed" events={events} error={error} area={area} onCancel={reset} />}
      </AnimatePresence>

      <AnimatePresence>
        {phase === 'results' && rec && (
          <Results
            key="results"
            rec={rec}
            events={events}
            area={area}
            season={season}
            irrigation={irrigation}
            objective={objective}
            onSeason={changeSeason}
            onIrrigation={changeIrrigation}
            onObjective={changeObjective}
            busy={busy}
            geometry={geometry}
            savedFieldId={savedFieldId}
            onSaved={setSavedFieldId}
            onNewField={reset}
            onOverlay={(v) => stage.current.toggleOverlay(v)}
          />
        )}
      </AnimatePresence>
    </main>
  )
}

/** On a phone the bottom sheet covers the lower part of the map: keep the field in the visible strip above it. */
function sheetPad(share = 0.58) {
  if (window.innerWidth >= 768) return {}
  return { padding: { top: 64, bottom: Math.round(window.innerHeight * share), left: 0, right: 0 } }
}

function padFor(phase) {
  const w = window.innerWidth
  if (w < 768) return { top: 72, bottom: phase === 'results' ? window.innerHeight * 0.7 + 16 : window.innerHeight * 0.62, left: 40, right: 40 }
  if (w < 900) return { top: 70, bottom: phase === 'results' ? window.innerHeight * 0.8 : 260, left: 30, right: 30 }
  return phase === 'results'
    ? { top: 120, bottom: 120, left: 60, right: Math.min(900, w * 0.6) + 50 }
    : { top: 160, bottom: 160, left: 440, right: 140 }
}

export const fade = {
  initial: { opacity: 0, y: 16, filter: 'blur(8px)' },
  animate: { opacity: 1, y: 0, filter: 'blur(0px)', transition: { duration: 0.7, ease: [0.2, 0.7, 0.2, 1] } },
  exit: { opacity: 0, y: 10, filter: 'blur(6px)', transition: { duration: 0.35 } },
}
export { motion }
