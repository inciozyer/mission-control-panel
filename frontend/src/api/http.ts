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

/** fetch() for the API: adds the bearer token, parses JSON and signs out on 401. */
export async function apiFetch<T>(path: string, init: RequestInit = {}): Promise<T> {
  const { token, logout } = useAuthStore.getState()
  const headers = new Headers(init.headers)
  if (token) headers.set('Authorization', `Bearer ${token}`)
  if (init.body && typeof init.body === 'string') headers.set('Content-Type', 'application/json')

  const response = await fetch(path, { ...init, headers })
  if (response.status === 401 && token) logout()
  if (!response.ok) throw new ApiError(response.status, await errorMessage(response))
  if (response.status === 204) return undefined as T
  return (await response.json()) as T
}
