import { useAuthStore } from '../features/auth/authStore'

export class ApiError extends Error {
  readonly status: number

  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

/** FastAPI puts the reason in ``detail``: a string, or a list of validation errors. */
async function errorMessage(response: Response): Promise<string> {
  try {
    const body = (await response.json()) as { detail?: unknown }
    if (typeof body.detail === 'string') return body.detail
    if (Array.isArray(body.detail)) {
      return body.detail
        .map((item: { msg?: string }) => item.msg?.replace(/^Value error, /, '') ?? '')
        .join('; ')
    }
  } catch {
    // Not JSON; fall through.
  }
  return `Request failed (${response.status})`
}

function send(path: string, init: RequestInit, token: string | null): Promise<Response> {
  const headers = new Headers(init.headers)
  if (token) headers.set('Authorization', `Bearer ${token}`)
  if (init.body && typeof init.body === 'string') headers.set('Content-Type', 'application/json')
  return fetch(path, { ...init, headers })
}

/**
 * fetch() for the API: adds the bearer token and parses JSON. On 401 it renews the token and
 * tries once more; if the session has ended, the renewal signs the user out.
 */
export async function apiFetch<T>(path: string, init: RequestInit = {}): Promise<T> {
  const { token, renew } = useAuthStore.getState()
  let response = await send(path, init, token)
  if (response.status === 401 && token) {
    // Another call may have renewed it in the meantime.
    const alreadyNew = useAuthStore.getState().token !== token
    if (alreadyNew || (await renew()) === 'renewed') {
      const fresh = useAuthStore.getState().token
      if (fresh) response = await send(path, init, fresh)
    }
  }
  if (!response.ok) throw new ApiError(response.status, await errorMessage(response))
  if (response.status === 204) return undefined as T
  return (await response.json()) as T
}
