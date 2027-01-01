import { fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { apiFetch } from '../../api/http'
import { LoginPage } from './LoginPage'
import { restoreSession, useAuthStore } from './authStore'
import { atLeast } from './types'

const tokenResponse = {
  access_token: 'jwt-token',
  token_type: 'bearer',
  expires_at: '2999-01-01T00:00:00Z',
  expires_in: 600,
  user: {
    id: 'u1',
    username: 'commander',
    display_name: 'Commander',
    role: 'commander',
    is_active: true,
    created_at: '2026-01-01T00:00:00Z',
  },
}

describe('auth', () => {
  beforeEach(async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response(null, { status: 204 }))
    await useAuthStore.getState().logout()
    vi.restoreAllMocks()
    localStorage.clear()
  })

  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('logs in with a demo account and keeps the session', async () => {
    const fetchMock = vi
      .spyOn(globalThis, 'fetch')
      .mockResolvedValue(new Response(JSON.stringify(tokenResponse)))
    render(<LoginPage showDemoAccounts />)

    fireEvent.click(screen.getByRole('button', { name: 'Commander' }))

    await vi.waitFor(() => expect(useAuthStore.getState().user?.role).toBe('commander'))
    const [, init] = fetchMock.mock.calls[0]
    expect(String(init?.body)).toBe('username=commander&password=commander123')
    expect(useAuthStore.getState().token).toBe('jwt-token')
    expect(JSON.stringify({ ...localStorage })).not.toContain('jwt-token')
  })

  it('shows an error for wrong credentials', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response('{}', { status: 401 }))
    render(<LoginPage showDemoAccounts={false} />)

    fireEvent.change(screen.getByLabelText('Username'), { target: { value: 'x' } })
    fireEvent.change(screen.getByLabelText('Password'), { target: { value: 'y' } })
    fireEvent.click(screen.getByRole('button', { name: 'Sign in' }))

    expect(await screen.findByRole('alert')).toHaveTextContent('Incorrect username or password')
    expect(useAuthStore.getState().user).toBeNull()
  })

  it('tells visitors of the public demo what happens to their input', () => {
    render(<LoginPage publicDemo />)

    expect(screen.getByText(/Public demo with simulated data/)).toBeInTheDocument()
    expect(screen.getByText(/visible to other visitors/)).toBeInTheDocument()
  })

  it('hides the demo accounts when they are not offered', () => {
    render(<LoginPage publicDemo={false} showDemoAccounts={false} />)

    expect(screen.queryByRole('button', { name: 'Commander' })).toBeNull()
  })

  const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status })
  const signedIn = () =>
    useAuthStore.setState({
      status: 'signed-in',
      token: 'old-token',
      user: tokenResponse.user as never,
    })

  it('renews an expired token once and repeats the calls', async () => {
    signedIn()
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockImplementation(async (url, init) => {
      if (url === '/api/v1/auth/refresh') return json(tokenResponse)
      const sent = new Headers(init?.headers).get('Authorization')
      return sent === 'Bearer jwt-token' ? json(['ok']) : json({ detail: 'expired' }, 401)
    })

    const answers = await Promise.all([apiFetch('/api/v1/tracks'), apiFetch('/api/v1/events')])

    expect(answers).toEqual([['ok'], ['ok']])
    const renewals = fetchMock.mock.calls.filter(([url]) => url === '/api/v1/auth/refresh')
    expect(renewals).toHaveLength(1)
  })

  it('signs out when the session has ended', async () => {
    signedIn()
    vi.spyOn(globalThis, 'fetch').mockImplementation(async () => json({ detail: 'ended' }, 401))

    await expect(apiFetch('/api/v1/tracks')).rejects.toThrow('ended')

    expect(useAuthStore.getState()).toMatchObject({ status: 'signed-out', token: null, user: null })
  })

  it('stays signed in while the server is unreachable', async () => {
    signedIn()
    vi.spyOn(globalThis, 'fetch').mockRejectedValue(new TypeError('offline'))

    expect(await useAuthStore.getState().renew()).toBe('failed')
    expect(useAuthStore.getState().token).toBe('old-token')
  })

  it('renews by itself before the token expires', async () => {
    vi.useFakeTimers()
    const fetchMock = vi
      .spyOn(globalThis, 'fetch')
      .mockImplementation(async () => json(tokenResponse))
    await useAuthStore.getState().login('commander', 'x')

    await vi.advanceTimersByTimeAsync(479_000)
    expect(fetchMock).toHaveBeenCalledTimes(1)
    await vi.advanceTimersByTimeAsync(2_000)
    expect(fetchMock).toHaveBeenCalledTimes(2)
    expect(fetchMock.mock.calls[1][0]).toBe('/api/v1/auth/refresh')
    vi.useRealTimers()
  })

  it('a renewal that answers after sign-out does not sign in again', async () => {
    signedIn()
    let answer!: (response: Response) => void
    vi.spyOn(globalThis, 'fetch').mockImplementation((url) =>
      url === '/api/v1/auth/refresh'
        ? new Promise((resolve) => (answer = resolve))
        : Promise.resolve(new Response(null, { status: 204 })),
    )
    const renewal = useAuthStore.getState().renew()
    await vi.waitFor(() => expect(answer).toBeDefined())
    await useAuthStore.getState().logout()
    answer(json(tokenResponse))

    expect(await renewal).toBe('ended')
    expect(useAuthStore.getState().token).toBeNull()
  })

  it('restores the session after a reload only if someone had signed in', async () => {
    const fetchMock = vi
      .spyOn(globalThis, 'fetch')
      .mockImplementation(async () => json(tokenResponse))
    restoreSession()
    expect(useAuthStore.getState().status).toBe('signed-out')
    expect(fetchMock).not.toHaveBeenCalled()

    localStorage.setItem('mcp.signed-in', '1')
    restoreSession()
    expect(useAuthStore.getState().status).toBe('restoring')
    await vi.waitFor(() => expect(useAuthStore.getState().status).toBe('signed-in'))
  })

  it('orders roles', () => {
    expect(atLeast('admin', 'commander')).toBe(true)
    expect(atLeast('operator', 'commander')).toBe(false)
  })
})
