import { Files, Plus, X } from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import { useDocuments } from '../hooks/useDocuments'
import { useUpload } from '../hooks/useUpload'
import type { User } from '../types'
import { ChatInterface } from './ChatInterface'
import { DocumentList } from './DocumentList'
import { DocumentUploader } from './DocumentUploader'
import { Logo } from './Logo'
import { StatusLight } from './StatusLight'

interface Props {
  user: User
  onSignOut: () => void
}

export function Workspace({ user, onSignOut }: Props) {
  const { documents, loading, error, refresh, upload, remove } = useDocuments()
  // Held here, so it survives the uploader moving between the main screen and the sidebar.
  const uploadStatus = useUpload(upload)
  const [selectedIds, setSelectedIds] = useState<string[]>([])
  const [chatKey, setChatKey] = useState(0)
  const [drawerOpen, setDrawerOpen] = useState(false)
  const menuRef = useRef<HTMLButtonElement>(null)
  const closeRef = useRef<HTMLButtonElement>(null)
  const mainRef = useRef<HTMLElement>(null)

  const toggleSelect = useCallback((id: string) => {
    setSelectedIds((prev) =>
      prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id],
    )
  }, [])

  const handleDelete = useCallback(
    async (id: string) => {
      await remove(id)
      setSelectedIds((prev) => prev.filter((x) => x !== id))
    },
    [remove],
  )

  const closeDrawer = useCallback(() => {
    setDrawerOpen(false)
    if (mainRef.current) mainRef.current.inert = false
    menuRef.current?.focus()
  }, [])

  useEffect(() => {
    const main = mainRef.current
    if (!drawerOpen || !main) return
    main.inert = true
    closeRef.current?.focus()
    const wide = window.matchMedia('(min-width: 768px)')
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && closeDrawer()
    const onWide = () => wide.matches && setDrawerOpen(false)
    window.addEventListener('keydown', onKey)
    wide.addEventListener('change', onWide)
    return () => {
      main.inert = false
      window.removeEventListener('keydown', onKey)
      wide.removeEventListener('change', onWide)
    }
  }, [drawerOpen, closeDrawer])

  const count = documents.length
  const libraryEmpty = !loading && !error && count === 0

  const scope = (): string => {
    if (loading || error || count === 0) return 'Your loan documents'
    if (selectedIds.length === 0) {
      return count === 1 ? `Searching ${documents[0].filename}` : `Searching all ${count} documents`
    }
    const only = selectedIds.length === 1 && documents.find((d) => d.document_id === selectedIds[0])
    return only ? `Searching ${only.filename}` : `Searching ${selectedIds.length} of ${count} documents`
  }

  const emptyLibrary = libraryEmpty ? (
    <div className="m-auto flex w-full max-w-lg flex-col items-center text-center">
      <h2 className="text-2xl font-semibold text-ink">Add a loan document</h2>
      <p className="mb-6 mt-2 text-muted">Then ask about its rates, dates, fees or obligations.</p>
      <DocumentUploader upload={uploadStatus} size="large" />
    </div>
  ) : null

  return (
    <div className="flex h-dvh overflow-hidden bg-page">
      {drawerOpen && (
        <div aria-hidden="true" onClick={closeDrawer} className="fixed inset-0 z-20 bg-ink/40 md:hidden" />
      )}

      {/* ── Sidebar (a drawer below md) ─────────────────────────────── */}
      <aside
        id="sidebar"
        aria-label="Documents and account"
        className={`fixed inset-y-0 left-0 z-30 flex w-80 max-w-[85vw] flex-shrink-0 flex-col
          border-r border-line bg-sunk pl-[env(safe-area-inset-left)] transition-[transform,visibility] duration-200
          md:visible md:static md:z-auto md:translate-x-0 md:shadow-none
          ${drawerOpen ? 'visible translate-x-0 shadow-xl' : 'invisible -translate-x-full'}`}
      >
        <div
          className="flex min-h-16 items-center justify-between gap-2 border-b border-line px-4 pb-2
            pt-[max(0.5rem,env(safe-area-inset-top))]"
        >
          <Logo withName />
          <button
            ref={closeRef}
            type="button"
            onClick={closeDrawer}
            aria-label="Close menu"
            className="btn-icon md:hidden"
          >
            <X aria-hidden="true" className="h-5 w-5" />
          </button>
        </div>

        <div className="flex min-h-0 flex-1 flex-col gap-4 overflow-y-auto p-4">
          {!libraryEmpty && <DocumentUploader upload={uploadStatus} disabled={loading} />}

          <div className="flex min-h-[9rem] flex-1 flex-col overflow-hidden">
            <div className="flex min-h-11 items-center justify-between gap-2">
              <div className="flex items-baseline gap-2">
                <h2 className="text-sm font-semibold text-ink">Documents</h2>
                {!loading && count > 0 && <span className="text-[0.8125rem] text-muted">{count}</span>}
              </div>
              {selectedIds.length > 0 && (
                <button type="button" onClick={() => setSelectedIds([])} className="link min-h-11 text-sm">
                  Clear selection
                </button>
              )}
            </div>
            {!loading && count >= 2 && selectedIds.length === 0 && (
              <p className="mb-2 text-[0.8125rem] text-muted">Tick documents to search only those.</p>
            )}
            <div className="-mx-1 flex-1 overflow-y-auto px-1 py-1">
              <DocumentList
                documents={documents}
                loading={loading}
                error={error}
                onRetry={refresh}
                selectedIds={selectedIds}
                onToggleSelect={toggleSelect}
                onDelete={handleDelete}
              />
            </div>
          </div>
        </div>

        <div
          className="flex items-center justify-between gap-2 border-t border-line px-4 pt-3
            pb-[max(0.75rem,env(safe-area-inset-bottom))]"
        >
          <span className="min-w-0 truncate text-sm text-muted" title={user.email}>
            {user.email}
          </span>
          <button type="button" onClick={onSignOut} className="btn-secondary flex-shrink-0">
            Sign out
          </button>
        </div>
      </aside>

      {/* ── Chat panel ───────────────────────────────────────────────── */}
      <main ref={mainRef} className="flex min-w-0 flex-1 flex-col overflow-hidden">
        <header
          className="flex min-h-16 flex-wrap items-center gap-x-3 gap-y-2 border-b border-line bg-white pb-2
            pl-[max(0.75rem,env(safe-area-inset-left))] pr-[max(0.75rem,env(safe-area-inset-right))]
            pt-[max(0.5rem,env(safe-area-inset-top))] md:px-6"
        >
          <button
            ref={menuRef}
            type="button"
            onClick={() => setDrawerOpen(true)}
            aria-expanded={drawerOpen}
            aria-controls="sidebar"
            className="btn-secondary flex-shrink-0 px-3 md:hidden"
          >
            <Files aria-hidden="true" className="h-4 w-4" />
            Documents
          </button>
          {/* On a phone the scope gets a row of its own, under the buttons. */}
          <h1 className="order-last min-w-0 basis-full truncate text-base font-semibold text-ink sm:order-none sm:flex-1 sm:basis-0">
            {scope()}
          </h1>
          <div className="ml-auto flex flex-shrink-0 items-center gap-3">
            <StatusLight />
            <button type="button" onClick={() => setChatKey((k) => k + 1)} className="btn-secondary px-3">
              <Plus aria-hidden="true" className="h-4 w-4" />
              New chat
            </button>
          </div>
        </header>

        {/* A new key discards the chat, including any answer still on its way. */}
        <ChatInterface key={chatKey} selectedDocumentIds={selectedIds} emptyLibrary={emptyLibrary} />
      </main>
    </div>
  )
}
