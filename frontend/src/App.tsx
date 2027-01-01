import { useState } from 'react'
import { AuditPanel } from './features/audit/AuditPanel'
import { LoginPage } from './features/auth/LoginPage'
import { UserBadge } from './features/auth/UserBadge'
import { useAuthStore } from './features/auth/authStore'
import { atLeast } from './features/auth/types'
import { EventLog } from './features/events/EventLog'
import { GeofencesPanel } from './features/geofences/GeofencesPanel'
import { useGeofenceStore } from './features/geofences/geofenceStore'
import { LiveStatus } from './features/live/LiveStatus'
import { useLiveTracks } from './features/live/useLiveTracks'
import { MapView } from './features/map/MapView'
import { MissionsPanel } from './features/missions/MissionsPanel'
import { useMissionStore } from './features/missions/missionStore'
import { ReplayToggle } from './features/replay/ReplayBar'
import { HealthStatus } from './features/system/HealthStatus'
import { TrackDetails } from './features/tracks/TrackDetails'
import { TrackList } from './features/tracks/TrackList'
import { UsersPanel } from './features/users/UsersPanel'

type Tab = 'tracks' | 'missions' | 'areas' | 'users' | 'audit'

export default function App() {
  const user = useAuthStore((state) => state.user)
  const status = useAuthStore((state) => state.status)
  if (status === 'restoring') {
    return (
      <div className="login">
        <p className="muted">Restoring your session…</p>
      </div>
    )
  }
  // Another tab may sign in as somebody else; the key then starts a fresh dashboard.
  return user ? <Dashboard key={user.id} /> : <LoginPage />
}

function Dashboard() {
  useLiveTracks()
  const user = useAuthStore((state) => state.user)!
  const [tab, setTab] = useState<Tab>('tracks')
  const tabs: { id: Tab; label: string }[] = [
    { id: 'tracks', label: 'Tracks' },
    { id: 'missions', label: 'Missions' },
    { id: 'areas', label: 'Areas' },
    ...(atLeast(user.role, 'admin')
      ? [
          { id: 'users' as Tab, label: 'Users' },
          { id: 'audit' as Tab, label: 'Audit' },
        ]
      : []),
  ]

  const openTab = (next: Tab) => {
    // A half-drawn shape belongs to the panel that started it.
    if (next !== 'missions') useMissionStore.getState().cancelDraft()
    if (next !== 'areas') useGeofenceStore.getState().cancelDraft()
    setTab(next)
  }

  return (
    <div className="app">
      <header className="topbar">
        <h1 className="topbar__title">Mission Control Panel</h1>
        <div className="topbar__status">
          <ReplayToggle />
          <LiveStatus />
          <HealthStatus />
          <UserBadge />
        </div>
      </header>
      <main className="workspace">
        <MapView />
        <aside className="sidebar">
          <nav className="tabs" role="tablist" aria-label="Panels">
            {tabs.map(({ id, label }) => (
              <button
                key={id}
                type="button"
                role="tab"
                aria-selected={tab === id}
                className="tabs__tab"
                onClick={() => openTab(id)}
              >
                {label}
              </button>
            ))}
          </nav>
          <div className="sidebar__tracks" role="tabpanel">
            {tab === 'tracks' && (
              <>
                <TrackDetails />
                <TrackList />
              </>
            )}
            {tab === 'missions' && <MissionsPanel />}
            {tab === 'areas' && <GeofencesPanel />}
            {tab === 'users' && <UsersPanel />}
            {tab === 'audit' && <AuditPanel />}
          </div>
          <section className="sidebar__events" aria-label="Events">
            <h2>Event log</h2>
            <EventLog />
          </section>
        </aside>
      </main>
    </div>
  )
}
