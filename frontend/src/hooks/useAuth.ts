import { useCallback, useEffect, useRef, useState } from 'react'
import { TOKEN_KEY, api, onUnauthorized, session } from '../services/api'
import type { AuthResponse, User } from '../types'

export type AuthState =
  | { status: 'checking' }
  | { status: 'anonymous'; notice?: string }
  | { status: 'unreachable'; message: string }
  | { status: 'signedIn'; user: User }

const EXPIRED = 'Your session ended. Please sign in again.'

export function useAuth() {
  const [state, setState] = useState<AuthState>({ status: 'checking' })
  // Ignores the result of a check that a newer action has replaced.
  const latest = useRef(0)

  const check = useCallback(async () => {
    const run = ++latest.current
    if (!session.get()) {
      setState({ status: 'anonymous' })
      return
    }
    setState({ status: 'checking' })
    try {
      const user = await api.me()
      if (run === latest.current) setState({ status: 'signedIn', user })
    } catch (e) {
      // A 401 is handled by the unauthorized handler. Anything else keeps the token.
      if (run === latest.current && session.get()) {
        setState({ status: 'unreachable', message: (e as Error).message })
      }
    }
  }, [])

  useEffect(() => {
    onUnauthorized(() => {
      latest.current++
      setState({ status: 'anonymous', notice: EXPIRED })
    })
    // Another tab signed in or out: drop this tab's data and check again.
    const onStorage = (e: StorageEvent) => {
      if (e.key === TOKEN_KEY || e.key === null) check()
    }
    window.addEventListener('storage', onStorage)
    check()
    return () => {
      onUnauthorized(null)
      window.removeEventListener('storage', onStorage)
    }
  }, [check])

  const signIn = useCallback(({ token, user }: AuthResponse) => {
    latest.current++
    session.set(token)
    setState({ status: 'signedIn', user })
  }, [])

  const signOut = useCallback(() => {
    latest.current++
    // The request reads the token before we clear it. Its outcome doesn't matter here.
    api.logout().catch(() => {})
    session.clear()
    setState({ status: 'anonymous' })
  }, [])

  return { state, signIn, signOut, retry: check }
}
