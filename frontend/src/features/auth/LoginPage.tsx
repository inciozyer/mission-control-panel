import { type FormEvent, useState } from 'react'
import { DEMO_MODE } from '../../config'
import { useAuthStore } from './authStore'

const DEMO_ACCOUNTS = [
  { username: 'operator', password: 'operator123', label: 'Operator' },
  { username: 'commander', password: 'commander123', label: 'Commander' },
  { username: 'admin', password: 'admin123', label: 'Admin' },
]

interface LoginPageProps {
  showDemoAccounts?: boolean
  publicDemo?: boolean
}

export function LoginPage({
  publicDemo = DEMO_MODE,
  showDemoAccounts = publicDemo || import.meta.env.DEV,
}: LoginPageProps) {
  const login = useAuthStore((state) => state.login)
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const signIn = async (name: string, secret: string) => {
    setBusy(true)
    setError(null)
    try {
      await login(name, secret)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Login failed')
    } finally {
      setBusy(false)
    }
  }

  const submit = (event: FormEvent) => {
    event.preventDefault()
    void signIn(username.trim(), password)
  }

  return (
    <div className="login">
      <form className="login__card" onSubmit={submit} aria-label="Sign in">
        <h1 className="login__title">Mission Control Panel</h1>
        <p className="muted">Sign in to continue</p>
        <label className="field">
          <span>Username</span>
          <input
            autoComplete="username"
            value={username}
            onChange={(e) => setUsername(e.target.value)}
            required
          />
        </label>
        <label className="field">
          <span>Password</span>
          <input
            type="password"
            autoComplete="current-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            required
          />
        </label>
        {error && (
          <p className="form-error" role="alert">
            {error}
          </p>
        )}
        <button className="btn btn--primary" type="submit" disabled={busy}>
          {busy ? 'Signing in…' : 'Sign in'}
        </button>
        {showDemoAccounts && (
          <div className="login__demo">
            <p className="muted">
              {publicDemo
                ? 'Public demo with simulated data. Pick a role to sign in:'
                : 'Demo accounts (development only):'}
            </p>
            <div className="login__demo-buttons">
              {DEMO_ACCOUNTS.map((account) => (
                <button
                  key={account.username}
                  type="button"
                  className="btn btn--ghost"
                  disabled={busy}
                  onClick={() => void signIn(account.username, account.password)}
                >
                  {account.label}
                </button>
              ))}
            </div>
            {publicDemo && (
              <p className="muted">
                Missions and areas you draw are visible to other visitors and are cleared
                regularly, so please do not enter personal information.
              </p>
            )}
          </div>
        )}
      </form>
    </div>
  )
}
