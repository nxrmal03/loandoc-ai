import { AuthScreen } from './components/AuthScreen'
import { Logo } from './components/Logo'
import { Workspace } from './components/Workspace'
import { useAuth } from './hooks/useAuth'

export default function App() {
  const { state, signIn, signOut, retry } = useAuth()

  if (state.status === 'signedIn') {
    // Keyed by user, so documents, chat and selection never carry over.
    return <Workspace key={state.user.email} user={state.user} onSignOut={signOut} />
  }

  if (state.status === 'anonymous') {
    return <AuthScreen notice={state.notice} onSignedIn={signIn} />
  }

  return (
    <main className="flex h-dvh flex-col items-center justify-center gap-4 bg-warm-100 px-6 text-center">
      <Logo size={48} />
      {state.status === 'checking' ? (
        <p role="status" className="text-sm text-warm-500">
          Checking your session…
        </p>
      ) : (
        <>
          <p role="alert" className="text-sm text-red-600">
            {state.message}
          </p>
          <div className="flex gap-2">
            <button
              type="button"
              onClick={retry}
              className="rounded-xl bg-purple-gradient px-4 py-2 text-sm font-semibold text-white shadow-soft"
            >
              Try again
            </button>
            <button
              type="button"
              onClick={signOut}
              className="rounded-xl border border-warm-300 bg-white px-4 py-2 text-sm font-medium text-warm-700"
            >
              Sign out
            </button>
          </div>
        </>
      )}
    </main>
  )
}
