import { useState } from 'react'
import type { DocumentMeta } from '../types'

interface Props {
  documents: DocumentMeta[]
  loading: boolean
  error: string | null
  onRetry: () => void
  selectedIds: string[]
  onToggleSelect: (id: string) => void
  onDelete: (id: string) => Promise<void>
}

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(0)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
}

export function DocumentList({ documents, loading, error, onRetry, ...rowProps }: Props) {
  if (loading) {
    return (
      <div role="status" aria-label="Loading documents" className="flex flex-col gap-2 py-2">
        {[1, 2].map((i) => (
          <div key={i} className="h-14 animate-pulse rounded-xl bg-warm-200" />
        ))}
      </div>
    )
  }

  return (
    <>
      {error && (
        <div role="alert" className="mb-2 rounded-xl border border-red-200 bg-red-50 px-3 py-2 text-[11px] text-red-600">
          <p className="break-words">Couldn't load your documents. {error}</p>
          <button type="button" onClick={onRetry} className="mt-1 font-semibold underline">
            Try again
          </button>
        </div>
      )}

      {!documents.length ? (
        !error && (
          <div className="flex flex-col items-center justify-center gap-2 py-8 text-center">
            <div className="flex h-10 w-10 items-center justify-center rounded-2xl bg-warm-200">
              <svg className="h-5 w-5 text-warm-400" viewBox="0 0 24 24" fill="none" aria-hidden="true">
                <path d="M9 13h6m-3-3v6m5 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z"
                  stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round"/>
              </svg>
            </div>
            <p className="text-xs text-warm-500">No documents yet</p>
          </div>
        )
      ) : (
        <ul className="flex flex-col gap-1.5">
          {documents.map((doc) => (
            <DocumentRow key={doc.document_id} doc={doc} {...rowProps} />
          ))}
        </ul>
      )}
    </>
  )
}

type RowProps = Pick<Props, 'selectedIds' | 'onToggleSelect' | 'onDelete'> & { doc: DocumentMeta }

function DocumentRow({ doc, selectedIds, onToggleSelect, onDelete }: RowProps) {
  const [confirming, setConfirming] = useState(false)
  const [deleting, setDeleting] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const selected = selectedIds.includes(doc.document_id)
  const ext = doc.filename.split('.').pop()?.toUpperCase() ?? 'DOC'

  const confirmDelete = async () => {
    setDeleting(true)
    setError(null)
    try {
      await onDelete(doc.document_id)
    } catch (e) {
      setError((e as Error).message)
      setDeleting(false)
    }
  }

  return (
    <li
      className={`group rounded-xl transition-colors duration-150
        ${selected ? 'bg-purple-100 ring-1 ring-purple-200' : 'hover:bg-warm-200/60'}`}
    >
      <div className="flex items-center gap-1 pr-1.5">
        <button
          type="button"
          onClick={() => onToggleSelect(doc.document_id)}
          aria-pressed={selected}
          className="flex min-w-0 flex-1 items-center gap-2.5 rounded-xl px-2.5 py-2.5 text-left
            focus-visible:outline focus-visible:outline-2 focus-visible:outline-purple-500"
        >
          <span
            aria-hidden="true"
            className={`flex h-8 w-8 flex-shrink-0 items-center justify-center rounded-lg text-[9px] font-bold tracking-wide
              ${selected ? 'bg-purple-600 text-white' : 'bg-warm-200 text-warm-500'}`}
          >
            {ext}
          </span>
          <span className="min-w-0 flex-1">
            <span
              className={`block truncate text-[11px] font-semibold leading-tight
                ${selected ? 'text-purple-800' : 'text-warm-700'}`}
              title={doc.filename}
            >
              {doc.filename}
            </span>
            <span className="mt-0.5 block text-[10px] text-warm-500">
              {doc.chunk_count} chunks · {formatBytes(doc.file_size_bytes)}
            </span>
          </span>
        </button>

        {/* Hidden until hover or focus only where the device can hover. */}
        {!confirming && (
          <button
            type="button"
            onClick={() => setConfirming(true)}
            aria-label={`Delete ${doc.filename}`}
            className="flex h-8 w-8 flex-shrink-0 items-center justify-center rounded-lg text-warm-400
              hover:bg-red-50 hover:text-red-500
              focus-visible:outline focus-visible:outline-2 focus-visible:outline-purple-500
              [@media(hover:hover)]:opacity-0
              [@media(hover:hover)]:group-hover:opacity-100
              [@media(hover:hover)]:group-focus-within:opacity-100"
          >
            <svg className="h-3.5 w-3.5" viewBox="0 0 24 24" fill="none" aria-hidden="true">
              <path d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16"
                stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round"/>
            </svg>
          </button>
        )}
      </div>

      {confirming && (
        <div role="group" aria-label={`Confirm deleting ${doc.filename}`} className="flex items-center gap-2 px-2.5 pb-2 text-[11px]">
          <span className="mr-auto text-warm-700">Delete this file?</span>
          <button
            type="button"
            autoFocus
            onClick={() => { setConfirming(false); setError(null) }}
            disabled={deleting}
            className="rounded-lg border border-warm-300 bg-white px-2 py-1 font-medium text-warm-700 disabled:opacity-50"
          >
            Cancel
          </button>
          <button
            type="button"
            onClick={confirmDelete}
            disabled={deleting}
            className="rounded-lg bg-red-600 px-2 py-1 font-semibold text-white disabled:opacity-50"
          >
            {deleting ? 'Deleting…' : 'Delete'}
          </button>
        </div>
      )}
      {error && (
        <p role="alert" className="break-words px-2.5 pb-2 text-[11px] text-red-600">
          {error}
        </p>
      )}
    </li>
  )
}
