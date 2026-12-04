/** Stream the field analysis. Calls onEvent for every stage update as it arrives. */
export async function analyzeField({ geometry, season, irrigation, objective }, onEvent, signal) {
  const res = await fetch('/api/analyze', {
    method: 'POST',
    headers: { 'content-type': 'application/json' },
    body: JSON.stringify({ geometry, season, irrigation, objective }),
    signal,
  })
  if (!res.ok || !res.body) throw new Error(`Analysis failed (${res.status})`)
  const reader = res.body.getReader()
  const decoder = new TextDecoder()
  let buf = ''
  for (;;) {
    const { value, done } = await reader.read()
    if (done) break
    buf += decoder.decode(value, { stream: true })
    let nl
    while ((nl = buf.indexOf('\n')) >= 0) {
      const line = buf.slice(0, nl).trim()
      buf = buf.slice(nl + 1)
      if (line) onEvent(JSON.parse(line))
    }
  }
}

export async function plan(body) {
  const res = await fetch('/api/plan', {
    method: 'POST',
    headers: { 'content-type': 'application/json' },
    body: JSON.stringify(body),
  })
  if (!res.ok) throw new Error(`Plan failed (${res.status})`)
  return res.json()
}

export async function getModel() {
  return (await fetch('/api/model')).json()
}

export async function searchPlaces(q) {
  return (await fetch(`/api/search?q=${encodeURIComponent(q)}`)).json()
}

/** Auto-detected inputs for a field point: planning season + water source from district irrigation data. */
export async function prefill(lat, lon) {
  const res = await fetch('/api/prefill', { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ lat, lon }) })
  if (!res.ok) throw new Error(`Prefill failed (${res.status})`)
  return res.json()
}
