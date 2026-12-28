import { Trash2 } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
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

// The user's own locale.
const DATE_FORMAT = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium' })

function describe(doc: DocumentMeta): string {
  const ext = doc.filename.split('.').pop()?.toUpperCase() ?? 'DOC'
  const uploaded = new Date(doc.uploaded_at)
  const parts = [ext, formatBytes(doc.file_size_bytes)]
  // format() throws on an invalid date.
  if (!Number.isNaN(uploaded.getTime())) parts.push(`${DATE_FORMAT.format(uploaded)}`)
  return parts.join(', ')
}

export function DocumentList({ documents, loading, error, onRetry, ...rowProps }: Props) {
  if (loading) {
    return (
      <div role="status" aria-label="Loading documents" className="flex flex-col gap-2 py-2">
        {[1, 2].map((i) => (
          <div key={i} className="h-14 animate-pulse rounded-md bg-line" />
        ))}
      </div>
    )
  }

  return (
    <>
      {error && (
        <div role="alert" className="mb-2 rounded-md bg-danger-tint px-3 py-2 text-sm text-danger">
          <p className="break-words">Couldn't load your documents. {error}</p>
          <button type="button" onClick={onRetry} className="link min-h-11">
            Try again
          </button>
        </div>
      )}

      {!documents.length ? (
        !error && <p className="py-4 text-sm text-muted">No documents yet</p>
      ) : (
        <ul className="flex flex-col gap-1">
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
  const deleteRef = useRef<HTMLButtonElement>(null)
  const cancelled = useRef(false)

  // The delete button is back only after the confirmation has gone.
  useEffect(() => {
    if (confirming || !cancelled.current) return
    cancelled.current = false
    deleteRef.current?.focus()
  }, [confirming])

  const cancelDelete = () => {
    cancelled.current = true
    setConfirming(false)
    setError(null)
  }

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
    <li className={`rounded-md transition-colors duration-150 ${selected ? 'bg-white' : 'hover:bg-white'}`}>
      <div className="flex items-start gap-1">
        <label className="flex min-h-11 min-w-0 flex-1 cursor-pointer items-start gap-3 py-2 pl-2">
          <input
            type="checkbox"
            checked={selected}
            onChange={() => onToggleSelect(doc.document_id)}
            className="mt-0.5 h-[18px] w-[18px] flex-shrink-0 cursor-pointer accent-brand"
          />
          <span className="min-w-0 flex-1">
            <span className="line-clamp-2 break-words text-sm font-medium text-ink" title={doc.filename}>
              {doc.filename}
            </span>
            <span className="mt-0.5 block text-[0.8125rem] text-muted">{describe(doc)}</span>
          </span>
        </label>

        {!confirming && (
          <button
            ref={deleteRef}
            type="button"
            onClick={() => setConfirming(true)}
            aria-label={`Delete ${doc.filename}`}
            className="btn-icon hover:bg-danger-tint hover:text-danger"
          >
            <Trash2 aria-hidden="true" className="h-[18px] w-[18px]" />
          </button>
        )}
      </div>

      {confirming && (
        <div
          role="group"
          aria-label={`Confirm deleting ${doc.filename}`}
          className="flex flex-wrap items-center justify-end gap-2 px-2 pb-2"
        >
          <span className="mr-auto text-sm text-ink">Delete this file?</span>
          <button type="button" autoFocus onClick={cancelDelete} disabled={deleting} className="btn-secondary min-h-11">
            Cancel
          </button>
          <button type="button" onClick={confirmDelete} disabled={deleting} className="btn-danger min-h-11">
            {deleting ? 'Deleting…' : 'Delete'}
          </button>
        </div>
      )}
      {error && (
        <p role="alert" className="break-words px-2 pb-2 text-[0.8125rem] text-danger">
          {error}
        </p>
      )}
    </li>
  )
}
