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
    <main className="flex h-dvh flex-col items-center justify-center gap-4 bg-page px-6 text-center">
      <Logo size={48} />
      {state.status === 'checking' ? (
        <p role="status" className="text-sm text-muted">
          Checking your session…
        </p>
      ) : (
        <>
          <p role="alert" className="max-w-sm break-words text-sm text-danger">
            {state.message}
          </p>
          <div className="flex gap-2">
            <button type="button" onClick={retry} className="btn-primary">
              Try again
            </button>
            <button type="button" onClick={signOut} className="btn-secondary">
              Sign out
            </button>
          </div>
        </>
      )}
    </main>
  )
}
