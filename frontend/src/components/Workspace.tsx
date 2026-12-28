import { useCallback, useEffect, useRef, useState } from 'react'
import { useDocuments } from '../hooks/useDocuments'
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

  const scope =
    selectedIds.length > 0
      ? `Searching ${selectedIds.length} document${selectedIds.length > 1 ? 's' : ''}`
      : 'Searching all documents'

  return (
    <div className="flex h-dvh overflow-hidden bg-warm-100">
      {drawerOpen && (
        <div aria-hidden="true" onClick={closeDrawer} className="fixed inset-0 z-20 bg-warm-900/40 md:hidden" />
      )}

      {/* ── Sidebar (a drawer below md) ─────────────────────────────── */}
      <aside
        id="sidebar"
        aria-label="Documents and account"
        className={`fixed inset-y-0 left-0 z-30 flex w-72 max-w-[85vw] flex-shrink-0 flex-col
          border-r border-warm-200 bg-sidebar-gradient transition-[transform,visibility] duration-200
          md:visible md:static md:z-auto md:translate-x-0
          ${drawerOpen ? 'visible translate-x-0' : 'invisible -translate-x-full'}`}
      >
        <div className="flex items-center justify-between border-b border-warm-200 px-5 py-4">
          <Logo size={36} variant="wordmark" />
          <button
            ref={closeRef}
            type="button"
            onClick={closeDrawer}
            aria-label="Close menu"
            className="h-9 w-9 rounded-lg text-xl text-warm-500 hover:bg-warm-200 md:hidden"
          >
            ×
          </button>
        </div>

        <div className="flex min-h-0 flex-1 flex-col gap-4 overflow-y-auto p-4">
          <DocumentUploader onUpload={upload} disabled={loading} />

          <div className="flex min-h-[9rem] flex-1 flex-col overflow-hidden">
            <div className="mb-3 flex items-center justify-between">
              <h2 className="text-[10px] font-semibold uppercase tracking-widest text-warm-500">
                Documents
              </h2>
              {selectedIds.length > 0 && (
                <span className="rounded-full bg-purple-100 px-2 py-0.5 text-[10px] font-semibold text-purple-600">
                  {selectedIds.length} selected
                </span>
              )}
            </div>
            <div className="-mx-1 flex-1 overflow-y-auto px-1 py-0.5">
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

          <div className="rounded-xl border border-purple-100 bg-lavender-100 px-3 py-2.5">
            <p className="text-[11px] leading-relaxed text-purple-600">
              {selectedIds.length > 0
                ? `Searching ${selectedIds.length} selected document${selectedIds.length > 1 ? 's' : ''} only.`
                : 'All documents will be searched. Select to narrow scope.'}
            </p>
          </div>
        </div>

        <div className="flex items-center justify-between gap-2 border-t border-warm-200 px-4 py-3">
          <span className="min-w-0 truncate text-xs text-warm-600" title={user.email}>
            {user.email}
          </span>
          <button
            type="button"
            onClick={onSignOut}
            className="flex-shrink-0 rounded-lg border border-warm-300 bg-white px-2.5 py-1.5 text-xs font-medium text-warm-700 hover:border-purple-400"
          >
            Sign out
          </button>
        </div>
      </aside>

      {/* ── Chat panel ───────────────────────────────────────────────── */}
      <main ref={mainRef} className="flex min-w-0 flex-1 flex-col overflow-hidden">
        <header className="flex items-center gap-3 border-b border-warm-200 bg-white/80 px-3 py-3 backdrop-blur-sm md:px-6">
          <button
            ref={menuRef}
            type="button"
            onClick={() => setDrawerOpen(true)}
            aria-label="Open menu"
            aria-expanded={drawerOpen}
            aria-controls="sidebar"
            className="flex h-9 w-9 flex-shrink-0 items-center justify-center rounded-lg text-warm-600 hover:bg-warm-200 md:hidden"
          >
            <svg className="h-5 w-5" viewBox="0 0 24 24" fill="none" aria-hidden="true">
              <path d="M4 6h16M4 12h16M4 18h16" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
            </svg>
          </button>
          <div className="min-w-0 flex-1">
            <h1 className="truncate text-sm font-semibold text-warm-800">Document Q&amp;A</h1>
            <p className="truncate text-xs text-warm-500">{scope}</p>
          </div>
          <button
            type="button"
            onClick={() => setChatKey((k) => k + 1)}
            className="flex-shrink-0 rounded-lg border border-purple-200 bg-purple-50 px-2.5 py-1.5 text-xs font-semibold text-purple-700 hover:bg-purple-100"
          >
            New chat
          </button>
          <StatusLight />
        </header>

        {/* A new key discards the chat, including any answer still on its way. */}
        <ChatInterface key={chatKey} selectedDocumentIds={selectedIds} />
      </main>
    </div>
  )
}
