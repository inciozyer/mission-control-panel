import { fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { apiFetch } from '../../api/http'
import { LoginPage } from './LoginPage'
import { useAuthStore } from './authStore'
import { atLeast } from './types'

const tokenResponse = {
  access_token: 'jwt-token',
  token_type: 'bearer',
  expires_at: '2999-01-01T00:00:00Z',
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
  beforeEach(() => {
    useAuthStore.getState().logout()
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
    expect(JSON.parse(localStorage.getItem('mcp.session')!).token).toBe('jwt-token')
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

  it('sends the token with API calls and signs out on 401', async () => {
    useAuthStore.setState({ token: 'jwt-token', user: tokenResponse.user as never })
    const fetchMock = vi
      .spyOn(globalThis, 'fetch')
      .mockResolvedValue(new Response(JSON.stringify({ detail: 'expired' }), { status: 401 }))

    await expect(apiFetch('/api/v1/tracks')).rejects.toThrow('expired')

    const headers = fetchMock.mock.calls[0][1]?.headers as Headers
    expect(headers.get('Authorization')).toBe('Bearer jwt-token')
    expect(useAuthStore.getState().token).toBeNull()
  })

  it('orders roles', () => {
    expect(atLeast('admin', 'commander')).toBe(true)
    expect(atLeast('operator', 'commander')).toBe(false)
  })
})
