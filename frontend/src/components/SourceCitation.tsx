import { useState } from 'react'
import type { SourceChunk } from '../types'

interface Props {
  sources: SourceChunk[]
}

const SHOWN_AT_FIRST = 2
// The server cuts each preview at this many characters.
const PREVIEW_CHARS = 300

function excerpt(preview: string): string {
  // Count code points, as the server does, not UTF-16 units.
  const cut = Array.from(preview).length >= PREVIEW_CHARS
  // End on a whole word, unless the cut text has no spaces.
  return cut ? `${preview.trim().replace(/\s+\S*$/, '')}…` : preview.trim()
}

/** The passages the search returned for the whole answer, set out as margin notes. */
export function SourceCitation({ sources }: Props) {
  const [showAll, setShowAll] = useState(false)

  if (!sources.length) return null

  const hidden = sources.length - SHOWN_AT_FIRST
  const shown = showAll ? sources : sources.slice(0, SHOWN_AT_FIRST)

  return (
    <div className="min-w-0">
      <h3 className="mb-3 text-sm font-semibold text-ink">Passages used</h3>
      <ol className="space-y-5">
        {shown.map((src, i) => (
          <li key={src.chunk_id} className="border-t border-line pt-3">
            <div className="flex items-start gap-2.5">
              <span className="flex h-[1.375rem] min-w-[1.375rem] flex-shrink-0 items-center justify-center
                rounded bg-mark px-1 text-[0.8125rem] font-semibold text-mark-ink">
                {i + 1}
              </span>
              <div className="min-w-0">
                <p className="line-clamp-2 break-words text-[0.8125rem] font-semibold text-ink" title={src.filename}>
                  {src.filename}
                </p>
                <p className="text-[0.8125rem] text-muted">
                  {src.page_num != null && `Page ${src.page_num}, `}
                  {(src.relevance_score * 100).toFixed(0)}% match
                </p>
              </div>
            </div>
            <p className="excerpt mt-2">{excerpt(src.text_preview)}</p>
          </li>
        ))}
      </ol>
      {hidden > 0 && (
        <button type="button" aria-expanded={showAll} onClick={() => setShowAll((all) => !all)}
          className="link mt-2 inline-flex min-h-11 items-center text-sm">
          {showAll ? 'Show fewer' : `Show ${hidden} more passage${hidden > 1 ? 's' : ''}`}
        </button>
      )}
    </div>
  )
}
