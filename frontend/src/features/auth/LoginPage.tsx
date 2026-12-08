import { type FormEvent, useState } from 'react'
import { useAuthStore } from './authStore'

const DEMO_ACCOUNTS = [
  { username: 'operator', password: 'operator123', label: 'Operator' },
  { username: 'commander', password: 'commander123', label: 'Commander' },
  { username: 'admin', password: 'admin123', label: 'Admin' },
]

export function LoginPage({ showDemoAccounts = import.meta.env.DEV }: { showDemoAccounts?: boolean }) {
  const login = useAuthStore((state) => state.login)
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    setBusy(true)
    setError(null)
    try {
      await login(username.trim(), password)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Login failed')
    } finally {
      setBusy(false)
    }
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
            <p className="muted">Demo accounts (development only):</p>
            <div className="login__demo-buttons">
              {DEMO_ACCOUNTS.map((account) => (
                <button
                  key={account.username}
                  type="button"
                  className="btn btn--ghost"
                  onClick={() => {
                    setUsername(account.username)
                    setPassword(account.password)
                  }}
                >
                  {account.label}
                </button>
              ))}
            </div>
          </div>
        )}
      </form>
    </div>
  )
}
