import { useCallback, useEffect, useState } from 'react'
import { ApiError, api } from '../services/api'
import type { DocumentMeta } from '../types'

export function useDocuments() {
  const [documents, setDocuments] = useState<DocumentMeta[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const refresh = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const { documents: docs } = await api.listDocuments()
      setDocuments(docs)
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    refresh()
  }, [refresh])

  const upload = useCallback(async (file: File): Promise<void> => {
    const uploaded = await api.uploadDocument(file)
    setDocuments((prev) => [
      ...prev.filter((d) => d.document_id !== uploaded.document_id),
      uploaded,
    ])
  }, [])

  const remove = useCallback(async (documentId: string): Promise<void> => {
    try {
      await api.deleteDocument(documentId)
    } catch (e) {
      // 404: it is already gone, so drop it from the list too.
      if (!(e instanceof ApiError && e.status === 404)) throw e
    }
    setDocuments((prev) => prev.filter((d) => d.document_id !== documentId))
  }, [])

  return { documents, loading, error, refresh, upload, remove }
}
