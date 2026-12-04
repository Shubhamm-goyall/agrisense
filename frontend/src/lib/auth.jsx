import { createContext, useCallback, useContext, useEffect, useState } from 'react'

const Ctx = createContext(null)
const KEY = 'agrisense.session'

export function AuthProvider({ children }) {
  const [session, setSession] = useState(() => {
    try { return JSON.parse(localStorage.getItem(KEY)) } catch { return null }
  })
  const [open, setOpen] = useState(false)

  useEffect(() => {
    if (session) localStorage.setItem(KEY, JSON.stringify(session))
    else localStorage.removeItem(KEY)
  }, [session])

  const call = useCallback(async (path, opts = {}) => {
    const res = await fetch(`/api${path}`, {
      ...opts,
      headers: { 'content-type': 'application/json', ...(session ? { authorization: `Bearer ${session.token}` } : {}), ...(opts.headers || {}) },
    })
    const data = await res.json().catch(() => ({}))
    if (res.status === 401 && session) setSession(null)
    if (!res.ok) throw new Error(data.error || `Request failed (${res.status})`)
    return data
  }, [session])

  const auth = async (mode, body) => {
    const data = await call(`/auth/${mode}`, { method: 'POST', body: JSON.stringify(body) })
    setSession({ token: data.token, user: data.user })
    return data
  }

  return (
    <Ctx.Provider value={{ user: session?.user, token: session?.token, call, auth, logout: () => setSession(null), open, setOpen }}>
      {children}
    </Ctx.Provider>
  )
}

export const useAuth = () => useContext(Ctx)
