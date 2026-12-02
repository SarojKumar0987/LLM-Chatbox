import { CheckCircle2, UploadCloud, XCircle } from 'lucide-react'
import { useRef, useState, type DragEvent } from 'react'

import { Spinner } from '@/components/common/Loader'
import { Button } from '@/components/ui/button'
import { Progress } from '@/components/ui/progress'
import { DOCUMENT_EXTENSIONS, MAX_UPLOAD_MB } from '@/config/constants'
import type { UploadItem } from '@/features/documents/hooks/useDocumentUpload'
import { cn } from '@/lib/utils'

interface FileUploaderProps {
  onFiles: (files: File[]) => void
  items: UploadItem[]
  maxFileSizeMb?: number | null
  disabled?: boolean
  disabledReason?: string
  onClear?: () => void
}

const STATUS_TEXT: Record<UploadItem['status'], string> = {
  hashing: 'Preparing…',
  uploading: 'Uploading',
  verifying: 'Checking file…',
  done: 'Uploaded; processing',
  error: 'Failed',
}

export function FileUploader({
  onFiles,
  items,
  maxFileSizeMb,
  disabled,
  disabledReason,
  onClear,
}: FileUploaderProps) {
  const input = useRef<HTMLInputElement>(null)
  const [dragging, setDragging] = useState(false)
  const limit = Math.min(maxFileSizeMb || MAX_UPLOAD_MB, MAX_UPLOAD_MB)

  const onDrop = (event: DragEvent) => {
    event.preventDefault()
    setDragging(false)
    if (disabled) return
    const files = Array.from(event.dataTransfer.files)
    if (files.length) onFiles(files)
  }

  return (
    <div className="space-y-3">
      <div
        role="button"
        tabIndex={disabled ? -1 : 0}
        aria-disabled={disabled}
        aria-label="Upload documents"
        onClick={() => !disabled && input.current?.click()}
        onKeyDown={(e) => {
          if ((e.key === 'Enter' || e.key === ' ') && !disabled) {
            e.preventDefault()
            input.current?.click()
          }
        }}
        onDragOver={(e) => {
          e.preventDefault()
          if (!disabled) setDragging(true)
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={onDrop}
        className={cn(
          'flex cursor-pointer flex-col items-center justify-center gap-2 rounded-xl border-2 border-dashed p-8 text-center transition-colors',
          dragging ? 'border-primary bg-accent' : 'hover:bg-accent/50',
          disabled && 'cursor-not-allowed opacity-60',
        )}
      >
        <UploadCloud className="size-8 text-muted-foreground" />
        <p className="font-medium">
          {disabled ? disabledReason : 'Drop files here or click to browse'}
        </p>
        <p className="text-xs text-muted-foreground">
          PDF, DOCX, TXT, CSV or Markdown · up to {limit} MB each
        </p>
        <input
          ref={input}
          type="file"
          multiple
          hidden
          accept={DOCUMENT_EXTENSIONS.join(',')}
          onChange={(e) => {
            const files = Array.from(e.target.files ?? [])
            e.target.value = ''
            if (files.length) onFiles(files)
          }}
        />
      </div>
      {items.length ? (
        <div className="space-y-2" aria-live="polite">
          {items.map((item) => (
            <div key={item.key} className="rounded-lg border p-3 text-sm">
              <div className="flex items-center gap-2">
                {item.status === 'done' ? (
                  <CheckCircle2 className="size-4 text-success" />
                ) : item.status === 'error' ? (
                  <XCircle className="size-4 text-destructive" />
                ) : (
                  <Spinner />
                )}
                <span className="min-w-0 flex-1 truncate">{item.fileName}</span>
                <span className="text-xs text-muted-foreground">
                  {STATUS_TEXT[item.status]}
                  {item.status === 'uploading' ? ` ${item.progress}%` : ''}
                </span>
              </div>
              {item.status === 'uploading' ? (
                <Progress value={item.progress} className="mt-2 h-1.5" />
              ) : null}
              {item.error ? <p className="mt-1 text-xs text-destructive">{item.error}</p> : null}
            </div>
          ))}
          {onClear && items.some((i) => i.status === 'done' || i.status === 'error') ? (
            <Button variant="ghost" size="sm" onClick={onClear}>
              Clear finished
            </Button>
          ) : null}
        </div>
      ) : null}
    </div>
  )
}
