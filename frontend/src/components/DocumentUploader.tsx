import { CircleAlert, CircleCheck, LoaderCircle, Upload as UploadIcon } from 'lucide-react'
import { useDropzone } from 'react-dropzone'
import type { Upload } from '../hooks/useUpload'

interface Props {
  upload: Upload
  disabled?: boolean
  /** compact is a row for the sidebar; large is for the empty library. */
  size?: 'compact' | 'large'
}

const MAX_BYTES = 25 * 1024 * 1024

export function DocumentUploader({ upload, disabled = false, size = 'compact' }: Props) {
  const { state, message, handleDrop } = upload
  const large = size === 'large'
  const busy = disabled || state === 'uploading'
  const { getRootProps, getInputProps, isDragActive } = useDropzone({
    onDrop: handleDrop,
    accept: {
      'application/pdf': ['.pdf'],
      'application/vnd.openxmlformats-officedocument.wordprocessingml.document': ['.docx'],
    },
    maxFiles: 1,
    maxSize: MAX_BYTES,
    disabled: busy,
  })

  const tone = isDragActive
    ? 'border-brand bg-brand-tint'
    : state === 'success'
    ? 'border-ok bg-ok-tint'
    : state === 'error'
    ? 'border-danger bg-danger-tint'
    : `border-line-strong bg-white ${busy ? '' : 'hover:border-brand'}`

  const Icon =
    state === 'uploading' ? LoaderCircle
    : state === 'success' ? CircleCheck
    : state === 'error' ? CircleAlert
    : UploadIcon
  const iconTone =
    state === 'uploading' ? 'animate-spin text-brand'
    : state === 'success' ? 'text-ok'
    : state === 'error' ? 'text-danger'
    : 'text-brand'

  return (
    <div
      {...getRootProps({ role: 'button', 'aria-disabled': busy })}
      className={`flex w-full flex-shrink-0 rounded-lg border border-dashed transition-colors duration-150
        ${large ? 'flex-col items-center gap-3 px-6 py-10 text-center' : 'items-center gap-3 px-3 py-3 text-left'}
        ${busy ? 'cursor-not-allowed' : 'cursor-pointer'}
        ${tone}`}
    >
      <input {...getInputProps({ 'aria-label': 'Choose a PDF or DOCX file to upload' })} />

      <Icon aria-hidden="true" className={`flex-shrink-0 ${large ? 'h-8 w-8' : 'h-5 w-5'} ${iconTone}`} />

      <div role="status" className={`min-w-0 ${large ? 'w-full' : 'flex-1'}`}>
        {state === 'uploading' ? (
          <>
            <p className="break-words text-sm font-medium text-ink">Reading {message}…</p>
            <p className="mt-0.5 text-[0.8125rem] text-muted">Scanned files may take longer.</p>
          </>
        ) : state === 'success' || state === 'error' ? (
          <p className={`break-words text-sm font-medium ${state === 'success' ? 'text-ok' : 'text-danger'}`}>
            {message}
          </p>
        ) : large ? null : (
          <>
            <p className="text-sm font-medium text-ink">{isDragActive ? 'Drop to upload' : 'Add a document'}</p>
            <p className="mt-0.5 text-[0.8125rem] text-muted">PDF or DOCX, up to 25 MB</p>
          </>
        )}
      </div>

      {large && (state === 'idle' || state === 'error') && (
        <>
          {/* Only looks like a button: the whole zone is the button. */}
          <span className="btn-primary">Choose a file</span>
          <span className="text-sm text-muted">{isDragActive ? 'Drop to upload' : 'or drop it here'}</span>
          <span className="text-[0.8125rem] text-muted">
            PDF or DOCX, up to 25 MB. Scanned files may take longer.
          </span>
        </>
      )}
    </div>
  )
}
