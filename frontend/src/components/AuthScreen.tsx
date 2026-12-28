import { CircleAlert, Eye, EyeOff } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import { api } from '../services/api'
import type { AuthResponse } from '../types'
import { Logo } from './Logo'

interface Props {
  notice?: string
  onSignedIn: (auth: AuthResponse) => void
}

export function AuthScreen({ notice, onSignedIn }: Props) {
  const [mode, setMode] = useState<'login' | 'register'>('login')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [code, setCode] = useState('')
  const [showPassword, setShowPassword] = useState(false)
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
    setShowPassword(false)
  }

  return (
    <div className="h-dvh overflow-y-auto bg-page lg:grid lg:grid-cols-2 lg:grid-rows-1 lg:overflow-hidden">
      <main
        className="flex min-h-full flex-col pb-[max(1.5rem,env(safe-area-inset-bottom))]
          pl-[max(1.5rem,env(safe-area-inset-left))] pr-[max(1.5rem,env(safe-area-inset-right))]
          pt-[max(1.5rem,env(safe-area-inset-top))] lg:min-h-0 lg:overflow-y-auto"
      >
        <div>
          <Logo withName />
        </div>
        <div className="flex flex-1 items-center justify-center py-8">
          <div className="w-full max-w-sm">
            <h1 className="text-2xl font-semibold text-ink">
              {register ? 'Create your account' : 'Sign in'}
            </h1>
            <p className="mb-6 mt-2 text-sm text-muted">
              Ask questions about your loan documents and see the passages behind each answer.
            </p>

            {notice && !error && (
              <p role="status" className="mb-4 rounded-md bg-brand-tint px-3 py-2 text-sm text-ink">
                {notice}
              </p>
            )}

            <form onSubmit={submit} className="flex flex-col gap-4">
              <div>
                <label htmlFor="email" className="mb-1.5 block text-sm font-medium text-ink">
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
                  className="field"
                />
              </div>
              <div>
                <label htmlFor="password" className="mb-1.5 block text-sm font-medium text-ink">
                  Password
                </label>
                <div className="relative">
                  <input
                    // A separate element per mode, so password managers see the right hint.
                    key={mode}
                    id="password"
                    name="password"
                    type={showPassword ? 'text' : 'password'}
                    autoComplete={register ? 'new-password' : 'current-password'}
                    autoCapitalize="none"
                    spellCheck={false}
                    required
                    minLength={register ? 10 : undefined}
                    maxLength={register ? 200 : undefined}
                    aria-describedby={register ? 'password-rule' : undefined}
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    className="field pr-12"
                  />
                  <button
                    type="button"
                    onClick={() => setShowPassword((v) => !v)}
                    aria-label={showPassword ? 'Hide password' : 'Show password'}
                    className="btn-icon absolute right-0 top-1/2 -translate-y-1/2"
                  >
                    {showPassword ? (
                      <EyeOff aria-hidden="true" className="h-5 w-5" />
                    ) : (
                      <Eye aria-hidden="true" className="h-5 w-5" />
                    )}
                  </button>
                </div>
                {register && (
                  <p id="password-rule" className="mt-1.5 text-[0.8125rem] text-muted">
                    Use 10 to 200 characters.
                  </p>
                )}
              </div>

              {register && codeRequired && (
                <div>
                  <label htmlFor="signup-code" className="mb-1.5 block text-sm font-medium text-ink">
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
                    className="field"
                  />
                </div>
              )}

              {register && codeRequired === null && (
                configError ? (
                  <p role="alert" className="break-words text-sm text-danger">
                    {configError}{' '}
                    <button type="button" onClick={loadConfig} className="link">
                      Try again
                    </button>
                  </p>
                ) : (
                  <p role="status" className="text-sm text-muted">
                    Checking signup requirements…
                  </p>
                )
              )}

              {error && (
                <div role="alert" className="flex gap-2 rounded-md bg-danger-tint px-3 py-2 text-sm text-danger">
                  <CircleAlert aria-hidden="true" className="mt-0.5 h-4 w-4 flex-shrink-0" />
                  <p className="min-w-0 break-words">{error}</p>
                </div>
              )}

              <button
                type="submit"
                disabled={busy || (register && codeRequired === null)}
                className="btn-primary w-full"
              >
                {busy
                  ? register ? 'Creating account…' : 'Signing in…'
                  : register ? 'Create account' : 'Sign in'}
              </button>
            </form>

            <p className="mt-4 text-sm text-muted">
              {register ? 'Already have an account?' : 'New here?'}{' '}
              <button type="button" onClick={switchMode} disabled={busy} className="link min-h-11">
                {register ? 'Sign in' : 'Create an account'}
              </button>
            </p>
          </div>
        </div>
      </main>

      {/* A made-up page, to show what an answer's evidence looks like. */}
      <aside aria-label="Example" className="hidden overflow-y-auto bg-brand-dark lg:flex lg:flex-col">
        <div className="m-auto w-full max-w-xl p-10">
          <div className="rounded-lg bg-white p-8">
            <p className="mb-4 text-[0.8125rem] text-muted">Example loan agreement, page 4</p>
            <p className="excerpt">
              5.1 The Borrower shall pay interest on the outstanding principal at 8.75% per annum, fixed for
              the first 36 months.
            </p>
            <p className="excerpt mt-3">
              5.2 Any instalment not received within 10 days of its due date shall attract a{' '}
              <mark className="bg-mark text-ink">late charge of 2% of the overdue amount</mark>.
            </p>
          </div>
          <p className="mt-8 text-xl font-semibold text-white">What happens if I pay late?</p>
          <p className="mt-2 text-base text-white">
            A payment more than 10 days late costs 2% of the overdue amount.
          </p>
        </div>
      </aside>
    </div>
  )
}
