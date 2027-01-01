import { type FormEvent, useEffect, useState } from 'react'
import { apiFetch } from '../../api/http'
import { DEMO_MODE } from '../../config'
import { useAuthStore } from '../auth/authStore'
import { ROLE_ORDER, type Role, type User } from '../auth/types'

const usersApi = {
  list: () => apiFetch<User[]>('/api/v1/users'),
  create: (body: { username: string; display_name: string; password: string; role: Role }) =>
    apiFetch<User>('/api/v1/users', { method: 'POST', body: JSON.stringify(body) }),
  update: (id: string, body: Partial<Pick<User, 'role' | 'is_active'>>) =>
    apiFetch<User>(`/api/v1/users/${id}`, { method: 'PATCH', body: JSON.stringify(body) }),
}

export function UsersPanel({ readOnly = DEMO_MODE }: { readOnly?: boolean }) {
  const me = useAuthStore((state) => state.user)
  const [users, setUsers] = useState<User[]>([])
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    usersApi
      .list()
      .then(setUsers)
      .catch((err: unknown) => setError(err instanceof Error ? err.message : 'Failed'))
  }, [])

  const replace = (updated: User) =>
    setUsers((current) => current.map((u) => (u.id === updated.id ? updated : u)))

  const change = async (user: User, body: Partial<Pick<User, 'role' | 'is_active'>>) => {
    setError(null)
    try {
      replace(await usersApi.update(user.id, body))
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Update failed')
    }
  }

  return (
    <div className="users">
      <h2>Users</h2>
      {readOnly && <p className="muted">User management is read-only in the public demo.</p>}
      <table className="users__table">
        <thead>
          <tr>
            <th>User</th>
            <th>Role</th>
            <th>Active</th>
          </tr>
        </thead>
        <tbody>
          {users.map((user) => {
            const self = user.id === me?.id
            return (
              <tr key={user.id} className={user.is_active ? '' : 'is-inactive'}>
                <td>
                  <strong>{user.username}</strong>
                  <div className="muted">{user.display_name}</div>
                </td>
                <td>
                  <select
                    aria-label={`Role of ${user.username}`}
                    value={user.role}
                    disabled={self || readOnly}
                    onChange={(e) => change(user, { role: e.target.value as Role })}
                  >
                    {ROLE_ORDER.map((role) => (
                      <option key={role} value={role}>
                        {role}
                      </option>
                    ))}
                  </select>
                </td>
                <td>
                  <input
                    type="checkbox"
                    aria-label={`${user.username} active`}
                    checked={user.is_active}
                    disabled={self || readOnly}
                    onChange={(e) => change(user, { is_active: e.target.checked })}
                  />
                </td>
              </tr>
            )
          })}
        </tbody>
      </table>
      {error && (
        <p className="form-error" role="alert">
          {error}
        </p>
      )}
      {!readOnly && (
        <NewUserForm onCreated={(user) => setUsers((current) => [...current, user])} />
      )}
    </div>
  )
}

function NewUserForm({ onCreated }: { onCreated: (user: User) => void }) {
  const [form, setForm] = useState({ username: '', display_name: '', password: '', role: 'operator' as Role })
  const [error, setError] = useState<string | null>(null)

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    setError(null)
    try {
      onCreated(await usersApi.create({ ...form, username: form.username.trim().toLowerCase() }))
      setForm({ username: '', display_name: '', password: '', role: 'operator' })
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not create user')
    }
  }

  return (
    <form className="planner" onSubmit={submit} aria-label="New user">
      <h2>Add user</h2>
      <label className="field">
        <span>Username</span>
        <input
          value={form.username}
          onChange={(e) => setForm({ ...form, username: e.target.value })}
          required
        />
      </label>
      <label className="field">
        <span>Display name</span>
        <input
          value={form.display_name}
          onChange={(e) => setForm({ ...form, display_name: e.target.value })}
          required
        />
      </label>
      <label className="field">
        <span>Password (min. 8)</span>
        <input
          type="password"
          autoComplete="new-password"
          value={form.password}
          minLength={8}
          onChange={(e) => setForm({ ...form, password: e.target.value })}
          required
        />
      </label>
      <label className="field">
        <span>Role</span>
        <select value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value as Role })}>
          {ROLE_ORDER.map((role) => (
            <option key={role} value={role}>
              {role}
            </option>
          ))}
        </select>
      </label>
      {error && (
        <p className="form-error" role="alert">
          {error}
        </p>
      )}
      <button type="submit" className="btn btn--primary">
        Create user
      </button>
    </form>
  )
}
