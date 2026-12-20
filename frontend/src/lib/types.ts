export type Role = 'owner' | 'manager' | 'cashier'

export interface User {
  id: string
  username: string
  full_name: string
  role: Role
  is_active: boolean
  totp_enabled: boolean
  version: number
  created_at: string
}

/** Returned by login and /auth/me. `csrf_token` must be echoed in `X-CSRF-Token`. */
export interface SessionInfo {
  user: User
  csrf_token: string
  permissions: string[]
}
