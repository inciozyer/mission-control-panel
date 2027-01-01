import { useEffect, useState } from 'react'
import { apiFetch } from '../../api/http'
import { DEMO_MODE } from '../../config'
import type { AuditEntry, AuditType } from './types'

const PAGE_SIZE = 50

const LABELS: Record<AuditType, string> = {
  login_succeeded: 'Signed in',
  login_failed: 'Failed sign-in',
  logout: 'Signed out',
  session_reuse: 'Copied session blocked',
  user_created: 'User created',
  user_renamed: 'User renamed',
  user_activated: 'User activated',
  user_deactivated: 'User deactivated',
  role_changed: 'Role changed',
  password_changed: 'Password changed',
}

const SEVERITY: Partial<Record<AuditType, 'warning' | 'critical'>> = {
  login_failed: 'warning',
  session_reuse: 'critical',
}

const FILTERS: Record<string, { label: string; types: AuditType[] }> = {
  all: { label: 'Everything', types: [] },
  problems: { label: 'Sign-in problems', types: ['login_failed', 'session_reuse'] },
  sessions: { label: 'Sign-ins and sign-outs', types: ['login_succeeded', 'logout'] },
  accounts: {
    label: 'Account changes',
    types: [
      'user_created',
      'user_renamed',
      'user_activated',
      'user_deactivated',
      'role_changed',
      'password_changed',
    ],
  },
}

function fetchPage(filter: string, before?: number): Promise<AuditEntry[]> {
  const query = new URLSearchParams({ limit: String(PAGE_SIZE) })
  for (const type of FILTERS[filter].types) query.append('type', type)
  if (before !== undefined) query.set('before', String(before))
  return apiFetch<AuditEntry[]>(`/api/v1/audit?${query}`)
}

function who(entry: AuditEntry): string {
  if (entry.actor && entry.target && entry.actor !== entry.target) {
    return `${entry.target}, by ${entry.actor}`
  }
  return entry.target ?? entry.actor ?? ''
}

export function AuditPanel({ publicDemo = DEMO_MODE }: { publicDemo?: boolean }) {
  const [filter, setFilter] = useState('all')
  const [refreshes, setRefreshes] = useState(0)
  const [entries, setEntries] = useState<AuditEntry[] | null>(null)
  const [hasMore, setHasMore] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const fail = (err: unknown) =>
    setError(err instanceof Error ? err.message : 'Could not load the log')

  const showPage = (page: AuditEntry[], older: AuditEntry[] = []) => {
    setError(null)
    setHasMore(page.length === PAGE_SIZE)
    setEntries([...older, ...page])
  }

  useEffect(() => {
    // Ignore an answer that arrives after the filter changed.
    let current = true
    fetchPage(filter)
      .then((page) => current && showPage(page))
      .catch((err: unknown) => current && fail(err))
    return () => {
      current = false
    }
  }, [filter, refreshes])

  const showOlder = (shown: AuditEntry[]) => {
    fetchPage(filter, shown[shown.length - 1].id)
      .then((page) => showPage(page, shown))
      .catch(fail)
  }

  return (
    <div className="audit">
      <h2>Security audit</h2>
      {publicDemo && (
        <p className="muted">
          Every visitor can read this in the public demo, so network addresses are not recorded.
        </p>
      )}
      <div className="audit__controls">
        <select
          aria-label="Show"
          value={filter}
          onChange={(e) => {
            setEntries(null)
            setFilter(e.target.value)
          }}
        >
          {Object.entries(FILTERS).map(([id, { label }]) => (
            <option key={id} value={id}>
              {label}
            </option>
          ))}
        </select>
        <button type="button" className="btn btn--ghost btn--small" onClick={() => setRefreshes((n) => n + 1)}>
          Refresh
        </button>
      </div>
      {error && (
        <p className="form-error" role="alert">
          {error}
        </p>
      )}
      {entries?.length === 0 && <p className="muted">No entries.</p>}
      <ol className="audit__list" aria-label="Security audit">
        {entries?.map((entry) => (
          <li key={entry.id} className={`audit__entry event-row--${SEVERITY[entry.type] ?? 'info'}`}>
            <div className="audit__line">
              <strong className="audit__type">{LABELS[entry.type]}</strong>
              <time className="muted" dateTime={entry.ts}>
                {new Date(entry.ts).toLocaleString([], {
                  dateStyle: 'short',
                  timeStyle: 'medium',
                  hour12: false,
                })}
              </time>
            </div>
            <div className="audit__line">
              <span>{who(entry)}</span>
              {entry.address && <span className="muted">{entry.address}</span>}
            </div>
            {entry.detail && <div className="muted">{entry.detail}</div>}
          </li>
        ))}
      </ol>
      {hasMore && entries && (
        <button
          type="button"
          className="btn btn--ghost btn--block"
          onClick={() => showOlder(entries)}
        >
          Show older
        </button>
      )}
    </div>
  )
}
