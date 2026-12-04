import maplibregl from 'maplibre-gl'
import { forwardRef, useEffect, useImperativeHandle, useRef } from 'react'
import { contains, maskFeature } from '../lib/region.js'

const STYLE = {
  version: 8,
  projection: { type: 'globe' },
  sources: {
    sat: {
      type: 'raster',
      tiles: ['https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}'],
      tileSize: 256,
      maxzoom: 19,
      attribution: 'Imagery © Esri, Maxar, Earthstar Geographics · Sentinel-2 © Copernicus',
    },
    labels: {
      type: 'raster',
      tiles: ['https://server.arcgisonline.com/ArcGIS/rest/services/Reference/World_Boundaries_and_Places/MapServer/tile/{z}/{y}/{x}'],
      tileSize: 256,
      maxzoom: 19,
    },
  },
  layers: [
    { id: 'bg', type: 'background', paint: { 'background-color': '#040806' } },
    { id: 'sat', type: 'raster', source: 'sat', paint: { 'raster-saturation': -0.08, 'raster-contrast': 0.06, 'raster-fade-duration': 400 } },
    { id: 'labels', type: 'raster', source: 'labels', paint: { 'raster-opacity': ['interpolate', ['linear'], ['zoom'], 3.5, 0, 6, 0.65, 12, 0.8, 16, 0.35] } },
  ],
  sky: {
    'sky-color': '#081820',
    'horizon-color': '#1d3b3f',
    'fog-color': '#071009',
    'sky-horizon-blend': 0.6,
    'horizon-fog-blend': 0.6,
    'fog-ground-blend': 0.8,
    'atmosphere-blend': ['interpolate', ['linear'], ['zoom'], 0, 1, 5, 1, 7, 0],
  },
}

const LEAF = '#c8f169'
const EMPTY = { type: 'FeatureCollection', features: [] }
const fc = (features) => ({ type: 'FeatureCollection', features })

const MapStage = forwardRef(function MapStage({ drawing, vertices, closed, analyzing, onAddVertex, onClose, onMove, onUserInteract, onOutside }, ref) {
  const el = useRef(null)
  const map = useRef(null)
  const spin = useRef(true)
  const state = useRef({})
  const region = useRef(null)
  state.current = { drawing, vertices, closed, onAddVertex, onClose, onOutside }

  useImperativeHandle(ref, () => ({
    get map() { return map.current },
    stopSpin() { spin.current = false },
    flyTo(opts) {
      spin.current = false
      map.current?.flyTo({ essential: true, padding: { left: 0, top: 0, right: 0, bottom: 0 }, ...opts })
    },
    fitField(bbox, padding) {
      map.current?.fitBounds([[bbox[0], bbox[1]], [bbox[2], bbox[3]]], {
        padding, pitch: 48, bearing: -14, duration: 2600, maxZoom: 17.3, essential: true,
      })
    },
    setOverlay(image, corners) {
      const m = map.current
      if (!m) return
      if (m.getLayer('ndvi')) m.removeLayer('ndvi')
      if (m.getSource('ndvi')) m.removeSource('ndvi')
      if (!image) return
      m.addSource('ndvi', { type: 'image', url: image, coordinates: corners })
      m.addLayer({ id: 'ndvi', type: 'raster', source: 'ndvi', paint: { 'raster-opacity': 0, 'raster-resampling': 'nearest', 'raster-fade-duration': 0 } }, 'field-glow')
      let t0
      const fade = (ts) => {
        t0 ??= ts
        const k = Math.min(1, (ts - t0) / 1400)
        if (m.getLayer('ndvi')) m.setPaintProperty('ndvi', 'raster-opacity', 0.92 * k)
        if (k < 1) requestAnimationFrame(fade)
      }
      requestAnimationFrame(fade)
    },
    /** Dim everything outside the service area, outline it and keep the camera inside it. */
    lockTo(reg) {
      const m = map.current
      if (!m || !reg) return
      region.current = reg
      const add = () => {
        if (!m.getSource('region')) {
          m.addSource('region-mask', { type: 'geojson', data: maskFeature(reg.boundary.geometry) })
          m.addSource('region', { type: 'geojson', data: reg.boundary })
          m.addLayer({ id: 'region-mask', type: 'fill', source: 'region-mask', paint: { 'fill-color': '#040806', 'fill-opacity': 0.62 } }, 'field-fill')
          m.addLayer({ id: 'region-line', type: 'line', source: 'region', paint: { 'line-color': LEAF, 'line-width': 1.6, 'line-opacity': 0.7, 'line-dasharray': [3, 2] } }, 'field-fill')
        }
        const [x0, y0, x1, y1] = reg.bbox
        m.setMaxBounds([[x0 - 1.2, y0 - 0.8], [x1 + 1.2, y1 + 0.8]])
        m.setMinZoom(6)
      }
      if (m.getSource('field')) add(); else m.once('load', add)
    },
    inRegion(lon, lat) {
      return !region.current || contains(region.current.boundary.geometry, lon, lat)
    },
    toggleOverlay(visible) {
      const m = map.current
      if (m?.getLayer('ndvi')) m.setLayoutProperty('ndvi', 'visibility', visible ? 'visible' : 'none')
    },
  }))

  // ---- create map once -----------------------------------------------------------
  useEffect(() => {
    const m = new maplibregl.Map({
      container: el.current,
      style: STYLE,
      center: [64, 22],
      zoom: window.innerWidth > 900 ? 2.15 : 1.3,
      pitch: 0,
      maxPitch: 70,
      attributionControl: { compact: true },
      fadeDuration: 200,
    })
    map.current = m
    window.__agrisenseMap = m
    // hero composition: globe sits in the right half, partly off-canvas
    if (window.innerWidth > 900) m.setPadding({ left: window.innerWidth * 0.52, top: window.innerHeight * 0.12, right: 0, bottom: 0 })
    else m.setPadding({ left: 0, top: 0, right: 0, bottom: window.innerHeight * 0.62 })

    m.on('load', () => {
      m.addSource('field', { type: 'geojson', data: EMPTY })
      m.addSource('draft', { type: 'geojson', data: EMPTY })
      m.addSource('scan', { type: 'geojson', data: EMPTY })
      m.addLayer({ id: 'field-fill', type: 'fill', source: 'field', filter: ['==', '$type', 'Polygon'], paint: { 'fill-color': LEAF, 'fill-opacity': 0.12 } })
      m.addLayer({ id: 'field-glow', type: 'line', source: 'field', paint: { 'line-color': LEAF, 'line-width': 10, 'line-blur': 8, 'line-opacity': 0.55 } })
      m.addLayer({ id: 'field-line', type: 'line', source: 'field', paint: { 'line-color': '#effcc9', 'line-width': 2.2 } })
      m.addLayer({ id: 'draft-line', type: 'line', source: 'draft', filter: ['==', '$type', 'LineString'], paint: { 'line-color': LEAF, 'line-width': 2, 'line-dasharray': [2, 1.4] } })
      m.addLayer({ id: 'draft-pts', type: 'circle', source: 'draft', filter: ['==', '$type', 'Point'], paint: {
        'circle-radius': ['case', ['get', 'first'], 7.5, 5], 'circle-color': ['case', ['get', 'first'], LEAF, '#ffffff'],
        'circle-stroke-color': LEAF, 'circle-stroke-width': 2.5,
      } })
      m.addLayer({ id: 'scan-glow', type: 'line', source: 'scan', paint: { 'line-color': LEAF, 'line-width': 14, 'line-blur': 12, 'line-opacity': 0.7 } })
      m.addLayer({ id: 'scan-line', type: 'line', source: 'scan', paint: { 'line-color': '#f4ffd6', 'line-width': 2 } })
    })

    const emitMove = () => {
      const c = m.getCenter()
      onMove?.({ lng: c.lng, lat: c.lat, zoom: m.getZoom(), pitch: m.getPitch() })
    }
    m.on('move', emitMove)

    // idle globe rotation until the user takes over
    let raf
    const rotate = () => {
      if (spin.current && m.getZoom() < 4) {
        const c = m.getCenter()
        m.setCenter([c.lng + 0.045, c.lat])
      }
      raf = requestAnimationFrame(rotate)
    }
    raf = requestAnimationFrame(rotate)
    const stop = () => { spin.current = false; onUserInteract?.() }
    m.on('mousedown', stop)
    m.on('touchstart', stop)
    m.on('wheel', stop)

    // drawing interactions
    m.on('click', (e) => {
      const s = state.current
      if (!s.drawing || s.closed) return
      if (s.vertices.length >= 3) {
        const p0 = m.project(s.vertices[0])
        if (Math.hypot(p0.x - e.point.x, p0.y - e.point.y) < 16) { s.onClose(); return }
      }
      if (region.current && !contains(region.current.boundary.geometry, e.lngLat.lng, e.lngLat.lat)) { s.onOutside?.(); return }
      s.onAddVertex([e.lngLat.lng, e.lngLat.lat])
    })
    m.on('dblclick', (e) => {
      const s = state.current
      if (s.drawing && !s.closed && s.vertices.length >= 3) { e.preventDefault(); s.onClose() }
    })
    m.on('mousemove', (e) => {
      const s = state.current
      if (!s.drawing || s.closed || !s.vertices.length || !m.getSource('draft')) return
      renderDraft(m, s.vertices, [e.lngLat.lng, e.lngLat.lat])
    })

    return () => { cancelAnimationFrame(raf); m.remove() }
  }, []) // eslint-disable-line react-hooks/exhaustive-deps

  // ---- reflect drawing state ------------------------------------------------------
  useEffect(() => {
    const m = map.current
    if (!m) return
    const apply = () => {
      if (!m.getSource('field')) return
      m.getCanvas().style.cursor = drawing && !closed ? 'crosshair' : ''
      if (drawing && !closed) m.doubleClickZoom.disable(); else m.doubleClickZoom.enable()
      if (closed && vertices.length >= 3) {
        m.getSource('field').setData(fc([{ type: 'Feature', properties: {}, geometry: { type: 'Polygon', coordinates: [[...vertices, vertices[0]]] } }]))
        m.getSource('draft').setData(EMPTY)
      } else {
        m.getSource('field').setData(EMPTY)
        renderDraft(m, vertices)
      }
    }
    // layers exist once 'load' has fired; isStyleLoaded() is false while tiles stream in, so don't wait on it
    if (m.getSource('field')) apply(); else m.once('load', apply)
  }, [drawing, vertices, closed])

  // ---- scanning animation ---------------------------------------------------------
  useEffect(() => {
    const m = map.current
    if (!m || !analyzing || !closed || vertices.length < 3) {
      m?.getSource('scan')?.setData(EMPTY)
      if (m?.getLayer('field-fill')) m.setPaintProperty('field-fill', 'fill-opacity', 0.12)
      return
    }
    const xs = vertices.map((v) => v[0]); const ys = vertices.map((v) => v[1])
    const [x0, x1, y0, y1] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)]
    let raf
    const tick = (ts) => {
      const t = (ts % 1900) / 1900
      const e = 0.5 - 0.5 * Math.cos(t * Math.PI * 2)
      const x = x0 + (x1 - x0) * e
      m.getSource('scan')?.setData(fc([{ type: 'Feature', properties: {}, geometry: { type: 'LineString', coordinates: [[x, y0 - (y1 - y0) * 0.08], [x, y1 + (y1 - y0) * 0.08]] } }]))
      m.setPaintProperty('field-fill', 'fill-opacity', 0.1 + 0.14 * (0.5 + 0.5 * Math.sin(ts / 260)))
      raf = requestAnimationFrame(tick)
    }
    raf = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(raf)
  }, [analyzing, closed, vertices])

  return <div ref={el} className="absolute inset-0" />
})

function renderDraft(m, vertices, cursor) {
  const pts = vertices.map((v, i) => ({ type: 'Feature', properties: { first: i === 0 && vertices.length >= 3 }, geometry: { type: 'Point', coordinates: v } }))
  const line = [...vertices, ...(cursor ? [cursor] : [])]
  const feats = [...pts]
  if (line.length >= 2) feats.unshift({ type: 'Feature', properties: {}, geometry: { type: 'LineString', coordinates: line } })
  m.getSource('draft')?.setData(fc(feats))
}

export default MapStage
