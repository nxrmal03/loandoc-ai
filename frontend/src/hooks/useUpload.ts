import { useCallback, useEffect, useRef, useState } from 'react'
import type { FileRejection } from 'react-dropzone'

export type UploadState = 'idle' | 'uploading' | 'success' | 'error'

function rejectionMessage(rejected: FileRejection[]): string {
  const { file, errors } = rejected[0]
  const codes = errors.map((e) => e.code)
  if (codes.includes('file-invalid-type')) return `${file.name} was not uploaded: only PDF and DOCX files work.`
  if (codes.includes('file-too-large')) return `${file.name} was not uploaded: it is over 25 MB.`
  if (codes.includes('too-many-files')) return 'Nothing was uploaded: add one file at a time.'
  return `${file.name} was not uploaded: ${errors[0]?.message ?? 'the file was rejected'}.`
}

/**
 * The state of the current upload. It lives above the uploader, so it survives
 * when the uploader moves between the empty screen and the sidebar.
 */
export function useUpload(onUpload: (file: File) => Promise<void>) {
  const [state, setState] = useState<UploadState>('idle')
  /** The file name while uploading; otherwise what happened. */
  const [message, setMessage] = useState('')
  const resetTimer = useRef<number>()

  useEffect(() => () => window.clearTimeout(resetTimer.current), [])

  const handleDrop = useCallback(
    async (accepted: File[], rejected: FileRejection[]) => {
      window.clearTimeout(resetTimer.current)
      if (rejected.length) {
        setState('error')
        setMessage(rejectionMessage(rejected))
        return
      }
      if (!accepted.length) return
      const { name } = accepted[0]
      setState('uploading')
      setMessage(name)
      try {
        await onUpload(accepted[0])
        setState('success')
        setMessage(`${name} is ready to search`)
        resetTimer.current = window.setTimeout(() => setState('idle'), 3000)
      } catch (e) {
        // Stays until the next attempt, so it can't be missed.
        setState('error')
        setMessage((e as Error).message)
      }
    },
    [onUpload],
  )

  return { state, message, handleDrop }
}

export type Upload = ReturnType<typeof useUpload>
