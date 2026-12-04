// Mirrors backend/services/weather.py + recommend.py so season / irrigation switches are instant.
export const SEASONS = {
  Kharif: { months: [6, 7, 8, 9, 10], label: 'Kharif', span: 'Jun – Oct', sow: 'June – July' },
  Rabi: { months: [11, 12, 1, 2, 3], label: 'Rabi', span: 'Nov – Mar', sow: 'Oct – Dec' },
  Zaid: { months: [3, 4, 5, 6], label: 'Zaid', span: 'Mar – Jun', sow: 'Mar – Apr' },
}
export const IRRIGATION = {
  rainfed: { mm: 0, label: 'Rainfed' },
  partial: { mm: 60, label: 'Partial' },
  assured: { mm: 140, label: 'Assured' },
}

export function seasonFeatures(normals, season) {
  const ms = SEASONS[season].months.map((m) => normals.months[m - 1])
  const avg = (k) => ms.reduce((s, m) => s + m[k], 0) / ms.length
  return { temperature: avg('temp'), humidity: avg('humidity'), rainfall: avg('rain') }
}

/** The season a farmer is planning for now (mirrors backend planning_season). */
export function currentSeason(d = new Date()) {
  const m = d.getMonth() + 1
  return m >= 9 ? 'Rabi' : m <= 4 ? 'Zaid' : 'Kharif'
}

export const FEATURE_META = {
  N: { label: 'Nitrogen', unit: 'kg/ha', min: 0, max: 140, step: 1 },
  P: { label: 'Phosphorus', unit: 'kg/ha', min: 5, max: 145, step: 1 },
  K: { label: 'Potassium', unit: 'kg/ha', min: 5, max: 205, step: 1 },
  ph: { label: 'Soil pH', unit: '', min: 3.5, max: 9.9, step: 0.1 },
  temperature: { label: 'Temperature', unit: '°C', min: 8, max: 44, step: 0.1 },
  humidity: { label: 'Humidity', unit: '%', min: 14, max: 100, step: 0.5 },
  rainfall: { label: 'Water / month', unit: 'mm', min: 20, max: 300, step: 1 },
}

export const fmt = (v, d = 1) => (v == null || Number.isNaN(v) ? '—' : Number(v).toFixed(d))
export const pct = (v, d = 0) => `${(v * 100).toFixed(d)}%`
export const MONTHS = ['J', 'F', 'M', 'A', 'M', 'J', 'J', 'A', 'S', 'O', 'N', 'D']
