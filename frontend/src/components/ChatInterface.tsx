import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react'
import { AlertCircle, ArrowUp } from 'lucide-react'
import ReactMarkdown from 'react-markdown'
import { SourceCitation } from './SourceCitation'
import { api } from '../services/api'
import type { ChatMessage, HistoryMessage } from '../types'

interface Props {
  selectedDocumentIds: string[]
  /** Shown in place of the start screen and question box while there is nothing to ask about. */
  emptyLibrary: ReactNode | null
}

function generateId(): string {
  return Math.random().toString(36).slice(2, 10)
}

const MAX_QUERY = 2000
const MAX_HISTORY_MESSAGES = 10
const MAX_HISTORY_CHARS = 4000
const PROMPTS = [
  'What is the interest rate, and can it change?',
  'What happens if a payment is late?',
  'What does it cost to repay early?',
  'Who are the borrower and the guarantors?',
]

function toHistory(messages: ChatMessage[]): HistoryMessage[] {
  return messages
    .filter((m) => !m.error)
    .map((m) => ({
      role: m.role,
      // Don't leave half of a surrogate pair at the cut.
      content: m.content.slice(0, MAX_HISTORY_CHARS).replace(/[\uD800-\uDBFF]$/, ''),
    }))
    .filter((m) => m.content.trim())
    .slice(-MAX_HISTORY_MESSAGES)
}

interface Exchange {
  question: ChatMessage
  answer?: ChatMessage
}

// Each question starts a block; the reply that follows it is its answer.
function toExchanges(messages: ChatMessage[]): Exchange[] {
  const exchanges: Exchange[] = []
  for (const message of messages) {
    if (message.role === 'user') exchanges.push({ question: message })
    else if (exchanges.length) exchanges[exchanges.length - 1].answer = message
  }
  return exchanges
}

function StartScreen({ onPrompt }: { onPrompt: (p: string) => void }) {
  return (
    <div className="mx-auto flex min-h-full w-full max-w-[1080px] flex-col justify-center px-4 py-8 md:px-8">
      <h2 className="text-2xl font-semibold text-ink">What do you want to check?</h2>
      <ul className="mt-5 grid grid-cols-1 gap-3 sm:grid-cols-2">
        {PROMPTS.map((p) => (
          <li key={p} className="flex">
            <button type="button" onClick={() => onPrompt(p)}
              className="min-h-11 w-full rounded-md border border-line bg-white px-4 py-3 text-left text-sm
                text-ink transition-colors duration-150 hover:border-brand hover:text-brand">
              {p}
            </button>
          </li>
        ))}
      </ul>
    </div>
  )
}

function Answer({ message }: { message: ChatMessage }) {
  const sources = message.sources ?? []
  return (
    <div className={`grid grid-cols-1 gap-y-6 ${
      sources.length ? 'xl:grid-cols-[minmax(0,1fr)_20rem] xl:gap-10' : ''}`}>
      <div className="min-w-0">
        <div className="answer">
          <ReactMarkdown
            // Answers quote uploaded files: never load remote images from them.
            disallowedElements={['img']}
            components={{
              a: ({ href, children }) => (
                <a href={href} target="_blank" rel="noopener noreferrer" className="link">
                  {children}
                </a>
              ),
            }}
          >
            {message.content}
          </ReactMarkdown>
        </div>
        {message.model_used && (
          <p className="mt-3 break-words text-[0.8125rem] text-muted">
            AI answer from {message.model_used.replace('models/', '')}. Check it against the passages.
          </p>
        )}
      </div>
      {sources.length > 0 && <SourceCitation sources={sources} />}
    </div>
  )
}

function Waiting() {
  return (
    <div role="status">
      <p className="text-sm text-muted">Looking through your documents…</p>
      <div aria-hidden="true" className="mt-3 max-w-[68ch] space-y-2.5">
        <div className="h-3 animate-pulse rounded bg-sunk" />
        <div className="h-3 w-11/12 animate-pulse rounded bg-sunk" />
        <div className="h-3 w-3/5 animate-pulse rounded bg-sunk" />
      </div>
    </div>
  )
}

export function ChatInterface({ selectedDocumentIds, emptyLibrary }: Props) {
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [input, setInput] = useState('')
  const [loading, setLoading] = useState(false)
  const [conversationId, setConversationId] = useState<string | undefined>()
  const logRef = useRef<HTMLDivElement>(null)
  const lastRef = useRef<HTMLElement>(null)
  const inputRef = useRef<HTMLTextAreaElement>(null)

  // Keep the latest question at the top, so a long answer is read from its start.
  useEffect(() => {
    const still = window.matchMedia('(prefers-reduced-motion: reduce)').matches
    const log = logRef.current
    const last = lastRef.current
    if (!log || !last) return
    // Not scrollIntoView: that also scrolls the page behind the log, which hides the header.
    const top = log.scrollTop + last.getBoundingClientRect().top - log.getBoundingClientRect().top
    log.scrollTo({ top, behavior: still ? 'auto' : 'smooth' })
  }, [messages])

  const ask = useCallback(
    async (query: string, earlier: ChatMessage[]) => {
      const question: ChatMessage = { id: generateId(), role: 'user', content: query }
      setMessages([...earlier, question])
      setLoading(true)

      try {
        const history = toHistory(earlier)
        const response = await api.query({
          query,
          document_ids: selectedDocumentIds.length ? selectedDocumentIds : undefined,
          conversation_id: conversationId,
          history: history.length ? history : undefined,
        })
        setConversationId(response.conversation_id)
        setMessages((prev) => [...prev, {
          id: generateId(),
          role: 'assistant',
          content: response.answer,
          sources: response.sources,
          model_used: response.model_used,
        }])
      } catch (e) {
        setMessages((prev) => prev.map((m) =>
          m.id === question.id ? { ...m, error: (e as Error).message } : m,
        ))
      } finally {
        setLoading(false)
        inputRef.current?.focus()
      }
    },
    [conversationId, selectedDocumentIds],
  )

  const send = () => {
    const query = input.trim()
    if (!query || loading) return
    setInput('')
    ask(query, messages)
  }

  const retry = (failed: ChatMessage) => {
    if (loading) return
    ask(failed.content, messages.filter((m) => m.id !== failed.id))
  }

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); send() }
  }

  const exchanges = toExchanges(messages)

  return (
    <div className="flex min-h-0 flex-1 flex-col bg-page">
      <div ref={logRef} role="log" aria-label="Conversation" className="min-h-0 flex-1 overflow-y-auto">
        {messages.length === 0 && !emptyLibrary && <StartScreen onPrompt={(p) => ask(p, [])} />}

        {messages.length > 0 && (
          <div className="mx-auto w-full max-w-[1080px] divide-y divide-line px-4 md:px-8">
            {exchanges.map(({ question, answer }, i) => (
              <article key={question.id} ref={i === exchanges.length - 1 ? lastRef : undefined} className="py-8">
                <p className="mb-4 max-w-[68ch] whitespace-pre-wrap break-words text-lg font-semibold text-ink">
                  <span className="sr-only">You asked: </span>
                  {question.content}
                </p>

                {answer && <Answer message={answer} />}

                {/* Failed question */}
                {question.error && (
                  <div role="alert" className="flex max-w-[68ch] items-start gap-3 rounded-lg bg-danger-tint p-4">
                    <AlertCircle size={20} aria-hidden="true" className="flex-shrink-0 text-danger" />
                    <div className="min-w-0">
                      <p className="break-words text-sm text-danger">{question.error}</p>
                      <button type="button" onClick={() => retry(question)} disabled={loading}
                        className="btn-secondary mt-3">
                        Try again
                      </button>
                    </div>
                  </div>
                )}

                {loading && !answer && !question.error && i === exchanges.length - 1 && <Waiting />}
              </article>
            ))}
          </div>
        )}

        {/* Below the conversation when the last document was deleted during it. */}
        {emptyLibrary && (
          <div className={`grid grid-cols-1 place-items-center px-4 py-8 md:px-8 ${messages.length ? '' : 'min-h-full'}`}>
            {emptyLibrary}
          </div>
        )}
      </div>

      {!emptyLibrary && (
        <div className="border-t border-line bg-white pt-3 pb-[calc(0.75rem+env(safe-area-inset-bottom))]">
          <div className="mx-auto w-full max-w-[1080px] px-4 md:px-8">
            <div className="flex items-end gap-3">
              <div className="flex min-w-0 flex-1">
                <label htmlFor="question" className="sr-only">Your question</label>
                <textarea
                  id="question"
                  aria-describedby="question-keys"
                  maxLength={MAX_QUERY}
                  ref={inputRef}
                  rows={1}
                  value={input}
                  onChange={(e) => setInput(e.target.value)}
                  onKeyDown={handleKeyDown}
                  placeholder="Ask about a rate, date or fee"
                  className="field max-h-40 min-h-12 resize-none overflow-y-auto [field-sizing:content]"
                />
                <span id="question-keys" className="sr-only">
                  Press Enter to send, Shift+Enter for a new line.
                </span>
              </div>
              <button type="button" onClick={send} disabled={!input.trim() || loading}
                className="btn-primary h-12 flex-shrink-0">
                <ArrowUp size={18} aria-hidden="true" />
                Ask
              </button>
            </div>
            <p className="mt-2 text-[0.8125rem] text-muted">
              AI can make mistakes. Check the document.
              {input.length > MAX_QUERY - 200 && ` ${input.length}/${MAX_QUERY}`}
            </p>
          </div>
        </div>
      )}
    </div>
  )
}
