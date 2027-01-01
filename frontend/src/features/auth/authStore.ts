import { create } from 'zustand'
import type { TokenResponse, User } from './types'

/** Only remembers that somebody signed in here, so first-time visitors cause no renewal call. */
const HINT_KEY = 'mcp.signed-in'
const RETRY_MS = 3_000

/** ``failed`` means the server could not be asked; the session may still be fine. */
export type RenewalResult = 'renewed' | 'ended' | 'failed'

interface AuthState {
  /** ``restoring``: after a page load, while the session cookie is exchanged for a token. */
  status: 'restoring' | 'signed-out' | 'signed-in'
  /** Short-lived access token. Kept in memory only, where injected scripts find no stored copy. */
  token: string | null
  user: User | null
  login: (username: string, password: string) => Promise<void>
  logout: () => Promise<void>
  /** Gets a new access token with the httpOnly session cookie (see ADR 0009). */
  renew: () => Promise<RenewalResult>
}

const SIGNED_OUT = { status: 'signed-out', token: null, user: null } as const

let renewTimer: ReturnType<typeof setTimeout> | undefined
let renewal: Promise<RenewalResult> | null = null
// Goes up with every sign-in and sign-out, so a late answer cannot undo them.
let epoch = 0

/** One tab at a time: the next one then already sends the cookie the previous one received. */
function oneTabAtATime<T>(task: () => Promise<T>): Promise<T> {
  return navigator.locks ? navigator.locks.request('mcp.renew', task) : task()
}

export const useAuthStore = create<AuthState>()((set, get) => {
  const renewIn = (ms: number) => {
    clearTimeout(renewTimer)
    renewTimer = setTimeout(() => void get().renew(), ms)
  }

  const signedIn = (data: TokenResponse) => {
    localStorage.setItem(HINT_KEY, '1')
    set({ status: 'signed-in', token: data.access_token, user: data.user })
    // Well before the end, and by duration: the clock of this computer may be wrong.
    renewIn(data.expires_in * 800)
  }

  const signedOut = () => {
    epoch += 1
    clearTimeout(renewTimer)
    localStorage.removeItem(HINT_KEY)
    set(SIGNED_OUT)
  }

  const requestRenewal = async (): Promise<RenewalResult> => {
    const startedIn = epoch
    let response: Response | null = null
    let data: TokenResponse | null = null
    try {
      response = await fetch('/api/v1/auth/refresh', { method: 'POST' })
      if (response.ok) data = (await response.json()) as TokenResponse
    } catch {
      // Offline or the server is restarting; handled below.
    }
    if (startedIn !== epoch) return get().token ? 'renewed' : 'ended'
    if (data) {
      signedIn(data)
      return 'renewed'
    }
    if (response?.status === 401) {
      signedOut()
      return 'ended'
    }
    renewIn(RETRY_MS)
    return 'failed'
  }

  return {
    ...SIGNED_OUT,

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
      epoch += 1
      signedIn(data)
    },

    logout: async () => {
      signedOut()
      try {
        await fetch('/api/v1/auth/logout', { method: 'POST' })
      } catch {
        // Without the hint this browser does not use the session again; the server ends it later.
      }
    },

    renew: () => {
      renewal ??= oneTabAtATime(requestRenewal).finally(() => {
        renewal = null
      })
      return renewal
    },
  }
})

/** Called once when the page loads. */
export function restoreSession(): void {
  // Left behind by versions that kept the token in localStorage.
  localStorage.removeItem('mcp.session')
  if (!localStorage.getItem(HINT_KEY)) return
  useAuthStore.setState({ status: 'restoring' })
  void useAuthStore.getState().renew()
}
