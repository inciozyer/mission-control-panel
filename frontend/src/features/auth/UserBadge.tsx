import { useAuthStore } from './authStore'

export function UserBadge() {
  const user = useAuthStore((state) => state.user)
  const logout = useAuthStore((state) => state.logout)
  if (!user) return null

  return (
    <span className="user-badge">
      <span className="user-badge__name">{user.display_name}</span>
      <span className={`role role--${user.role}`}>{user.role}</span>
      <button type="button" className="btn btn--ghost btn--small" onClick={() => void logout()}>
        Sign out
      </button>
    </span>
  )
}
