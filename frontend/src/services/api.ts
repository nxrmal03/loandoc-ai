import type {
  AuthResponse,
  DocumentMeta,
  HealthResponse,
  HistoryMessage,
  QueryResponse,
  UploadResponse,
  User,
} from '../types'

// In dev: Vite proxies /api → localhost:8000
// In production: VITE_API_URL=https://your-backend.onrender.com
const BASE = (import.meta.env.VITE_API_URL ?? '').replace(/\/+$/, '') + '/api'

export const TOKEN_KEY = 'loandoc.token'

export const session = {
  get: (): string | null => localStorage.getItem(TOKEN_KEY),
  set: (token: string) => localStorage.setItem(TOKEN_KEY, token),
  clear: () => localStorage.removeItem(TOKEN_KEY),
}

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message)
    this.name = 'ApiError'
  }
}

let unauthorizedHandler: (() => void) | null = null

/** Called when the server rejects the current session token. */
export function onUnauthorized(handler: (() => void) | null) {
  unauthorizedHandler = handler
}

function errorMessage(detail: unknown, status: number): string {
  if (typeof detail === 'string' && detail) return detail
  if (Array.isArray(detail) && detail.length) {
    return detail
      .map((item: { loc?: (string | number)[]; msg?: string }) => {
        const field = item.loc?.filter((part) => part !== 'body').join('.')
        return field ? `${field}: ${item.msg}` : String(item.msg)
      })
      .join('; ')
  }
  return `Request failed (${status}).`
}

interface Options extends RequestInit {
  auth?: boolean
}

async function request<T>(path: string, { auth, ...init }: Options = {}): Promise<T> {
  const headers = new Headers(init.headers)
  const token = auth ? session.get() : null
  if (token) headers.set('Authorization', `Bearer ${token}`)

  let res: Response
  try {
    res = await fetch(`${BASE}${path}`, { ...init, headers })
  } catch {
    throw new ApiError(0, "Can't reach the server.")
  }

  if (!res.ok) {
    const body = await res.json().catch(() => null)
    // A late 401 for an older token must not end a newer session.
    if (res.status === 401 && auth && session.get() === token) {
      session.clear()
      unauthorizedHandler?.()
    }
    throw new ApiError(res.status, errorMessage(body?.detail, res.status))
  }
  if (res.status === 204) return undefined as T
  try {
    return (await res.json()) as T
  } catch {
    throw new ApiError(res.status, 'The server sent an unreadable response.')
  }
}

function json(body: unknown): Options {
  return {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  }
}

export const api = {
  health(signal?: AbortSignal): Promise<HealthResponse> {
    return request('/health', { signal })
  },

  authConfig(): Promise<{ signup_code_required: boolean }> {
    return request('/auth/config')
  },

  register(payload: {
    email: string
    password: string
    signup_code?: string
  }): Promise<AuthResponse> {
    return request('/auth/register', json(payload))
  },

  login(payload: { email: string; password: string }): Promise<AuthResponse> {
    return request('/auth/login', json(payload))
  },

  me(): Promise<User> {
    return request('/auth/me', { auth: true })
  },

  logout(): Promise<void> {
    return request('/auth/logout', { method: 'POST', auth: true })
  },

  uploadDocument(file: File): Promise<UploadResponse> {
    const form = new FormData()
    form.append('file', file)
    return request('/documents/upload', { method: 'POST', body: form, auth: true })
  },

  listDocuments(): Promise<{ documents: DocumentMeta[]; total: number }> {
    return request('/documents', { auth: true })
  },

  deleteDocument(documentId: string): Promise<void> {
    return request(`/documents/${encodeURIComponent(documentId)}`, {
      method: 'DELETE',
      auth: true,
    })
  },

  query(payload: {
    query: string
    document_ids?: string[]
    conversation_id?: string
    history?: HistoryMessage[]
  }): Promise<QueryResponse> {
    return request('/query', { ...json(payload), auth: true })
  },
}
