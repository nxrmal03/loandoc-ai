export interface User {
  email: string
}

export interface AuthResponse {
  token: string
  user: User
}

export interface DocumentMeta {
  document_id: string
  filename: string
  file_size_bytes: number
  chunk_count: number
  uploaded_at: string
  content_type: string
}

export type UploadResponse = DocumentMeta & { status: string }

export interface SourceChunk {
  document_id: string
  filename: string
  chunk_id: string
  page_num: number | null
  text_preview: string
  relevance_score: number
}

export interface HistoryMessage {
  role: 'user' | 'assistant'
  content: string
}

export interface ChatMessage extends HistoryMessage {
  id: string
  sources?: SourceChunk[]
  model_used?: string | null
  /** Set on a question that got no answer. It is left out of history. */
  error?: string
}

export interface QueryResponse {
  answer: string
  sources: SourceChunk[]
  conversation_id: string
  model_used: string | null
}

export interface HealthResponse {
  status: 'ok' | 'degraded'
  chroma_connected: boolean
  version: string
}
