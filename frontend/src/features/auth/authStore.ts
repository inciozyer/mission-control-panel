import { create } from 'zustand'
import type { TokenResponse, User } from './types'

const STORAGE_KEY = 'mcp.session'

interface Session {
  token: string
  user: User
  expiresAt: string
}

interface AuthState {
  token: string | null
  user: User | null
  expiresAt: string | null
  login: (username: string, password: string) => Promise<void>
  logout: () => void
}

// The token is kept in localStorage so a page reload keeps the session. Trade-off: any script
// on the page could read it; an httpOnly cookie would avoid that (see ADR 0004).
function loadSession(): Session | null {
  try {
    const session = JSON.parse(localStorage.getItem(STORAGE_KEY) ?? 'null') as Session | null
    if (session && new Date(session.expiresAt).getTime() > Date.now()) return session
  } catch {
    // Corrupt entry: start signed out.
  }
  localStorage.removeItem(STORAGE_KEY)
  return null
}

const initial = loadSession()

export const useAuthStore = create<AuthState>()((set) => ({
  token: initial?.token ?? null,
  user: initial?.user ?? null,
  expiresAt: initial?.expiresAt ?? null,

  login: async (username, password) => {
    const response = await fetch('/api/v1/auth/login', {
      method: 'POST',
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
      body: new URLSearchParams({ username, password }),
    })
    if (!response.ok) {
      throw new Error(
        response.status === 401
          ? 'Incorrect username or password'
          : response.status === 429
            ? 'Too many attempts, wait a minute and try again'
            : 'Login failed, try again',
      )
    }
    const data = (await response.json()) as TokenResponse
    const session: Session = { token: data.access_token, user: data.user, expiresAt: data.expires_at }
    localStorage.setItem(STORAGE_KEY, JSON.stringify(session))
    set(session)
  },

  logout: () => {
    localStorage.removeItem(STORAGE_KEY)
    set({ token: null, user: null, expiresAt: null })
  },
}))
