import { useCallback, useEffect, useState } from 'react'
import { api } from '../services/api'
import type { AuthResponse } from '../types'
import { Logo } from './Logo'

interface Props {
  notice?: string
  onSignedIn: (auth: AuthResponse) => void
}

const INPUT = `w-full rounded-xl border border-warm-300 bg-warm-50 px-4 py-2.5 text-base md:text-sm
  text-warm-900 focus:outline-none focus:ring-2 focus:ring-purple-400 focus:bg-white`

export function AuthScreen({ notice, onSignedIn }: Props) {
  const [mode, setMode] = useState<'login' | 'register'>('login')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [code, setCode] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  // null until the server has said whether a signup code is needed
  const [codeRequired, setCodeRequired] = useState<boolean | null>(null)
  const [configError, setConfigError] = useState<string | null>(null)

  const register = mode === 'register'

  const loadConfig = useCallback(async () => {
    setConfigError(null)
    try {
      const { signup_code_required } = await api.authConfig()
      setCodeRequired(signup_code_required)
    } catch (e) {
      setConfigError((e as Error).message)
    }
  }, [])

  useEffect(() => {
    if (register && codeRequired === null) loadConfig()
  }, [register, codeRequired, loadConfig])

  const submit = async (e: React.FormEvent) => {
    e.preventDefault()
    setBusy(true)
    setError(null)
    try {
      const auth = register
        ? await api.register({
            email: email.trim(),
            password,
            signup_code: codeRequired ? code : undefined,
          })
        : await api.login({ email: email.trim(), password })
      onSignedIn(auth)
    } catch (err) {
      setError((err as Error).message)
      setBusy(false)
    }
  }

  const switchMode = () => {
    setMode(register ? 'login' : 'register')
    setError(null)
    setPassword('')
  }

  return (
    <main className="h-dvh overflow-y-auto bg-warm-100">
      <div className="flex min-h-full items-center justify-center p-4">
        <div className="w-full max-w-sm rounded-2xl border border-warm-200 bg-white p-6 shadow-medium">
          <div className="mb-5 flex justify-center">
            <Logo size={48} variant="full" />
          </div>
          <h1 className="mb-4 text-center text-sm font-semibold text-warm-800">
            {register ? 'Create your account' : 'Sign in'}
          </h1>

          {notice && !error && (
            <p role="status" className="mb-4 rounded-xl border border-purple-100 bg-lavender-100 px-3 py-2 text-xs text-purple-700">
              {notice}
            </p>
          )}

          <form onSubmit={submit} className="flex flex-col gap-3">
            <div>
              <label htmlFor="email" className="mb-1 block text-xs font-medium text-warm-600">
                Email
              </label>
              <input
                id="email"
                name="email"
                type="email"
                autoComplete="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className={INPUT}
              />
            </div>
            <div>
              <label htmlFor="password" className="mb-1 block text-xs font-medium text-warm-600">
                Password
              </label>
              <input
                // A separate element per mode, so password managers see the right hint.
                key={mode}
                id="password"
                name="password"
                type="password"
                autoComplete={register ? 'new-password' : 'current-password'}
                required
                minLength={register ? 10 : undefined}
                maxLength={register ? 200 : undefined}
                aria-describedby={register ? 'password-rule' : undefined}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className={INPUT}
              />
              {register && (
                <p id="password-rule" className="mt-1 text-[11px] text-warm-500">
                  Use 10 to 200 characters.
                </p>
              )}
            </div>

            {register && codeRequired && (
              <div>
                <label htmlFor="signup-code" className="mb-1 block text-xs font-medium text-warm-600">
                  Signup code
                </label>
                <input
                  id="signup-code"
                  name="signup-code"
                  type="text"
                  autoComplete="off"
                  required
                  value={code}
                  onChange={(e) => setCode(e.target.value)}
                  className={INPUT}
                />
              </div>
            )}

            {register && codeRequired === null && (
              configError ? (
                <p role="alert" className="text-xs text-red-600">
                  {configError}{' '}
                  <button type="button" onClick={loadConfig} className="font-semibold underline">
                    Try again
                  </button>
                </p>
              ) : (
                <p role="status" className="text-xs text-warm-500">
                  Checking signup requirements…
                </p>
              )
            )}

            {error && (
              <p role="alert" className="rounded-xl border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-600 break-words">
                {error}
              </p>
            )}

            <button
              type="submit"
              disabled={busy || (register && codeRequired === null)}
              className="mt-1 rounded-xl bg-purple-gradient px-4 py-2.5 text-sm font-semibold text-white
                shadow-soft disabled:cursor-not-allowed disabled:opacity-40"
            >
              {busy
                ? register ? 'Creating account…' : 'Signing in…'
                : register ? 'Create account' : 'Sign in'}
            </button>
          </form>

          <p className="mt-4 text-center text-xs text-warm-500">
            {register ? 'Already have an account?' : 'New here?'}{' '}
            <button type="button" onClick={switchMode} disabled={busy} className="font-semibold text-purple-600 underline">
              {register ? 'Sign in' : 'Create an account'}
            </button>
          </p>
        </div>
      </div>
    </main>
  )
}
