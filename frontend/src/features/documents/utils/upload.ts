import { DOCUMENT_EXTENSIONS, MAX_UPLOAD_MB } from '@/config/constants'
import { env } from '@/config/env'

export interface UploadTargetInfo {
  method: string
  url: string
  fields: unknown
  headers: unknown
}

/** Checks done before anything is sent (the server checks again: type, signature, size,
 * plan limits, malware scan). Returns an error message or null. */
export function validateFile(file: File, maxFileSizeMb: number | null | undefined): string | null {
  const name = file.name.toLowerCase()
  if (!DOCUMENT_EXTENSIONS.some((ext) => name.endsWith(ext))) {
    return `${file.name}: unsupported type (PDF, DOCX, TXT, CSV or Markdown)`
  }
  if (file.size === 0) return `${file.name} is empty`
  const limitMb = Math.min(maxFileSizeMb || MAX_UPLOAD_MB, MAX_UPLOAD_MB)
  if (file.size > limitMb * 1024 * 1024) return `${file.name} is larger than ${limitMb} MB`
  return null
}

export async function sha256Hex(file: File): Promise<string | null> {
  if (!crypto.subtle) return null
  const digest = await crypto.subtle.digest('SHA-256', await file.arrayBuffer())
  return Array.from(new Uint8Array(digest), (b) => b.toString(16).padStart(2, '0')).join('')
}

function asStringRecord(value: unknown): Record<string, string> {
  if (!value || typeof value !== 'object') return {}
  return Object.fromEntries(
    Object.entries(value as Record<string, unknown>).filter(
      (entry): entry is [string, string] => typeof entry[1] === 'string',
    ),
  )
}

/** The backend's own upload endpoint (local storage) is called through our API origin
 * with the Bearer token; presigned storage URLs (S3) are called as given, without it. */
function resolveTarget(url: string): { url: string; ownEndpoint: boolean } {
  try {
    const parsed = new URL(url, window.location.origin)
    if (parsed.pathname.startsWith('/api/uploads/')) {
      return { url: `${env.restUrl}${parsed.pathname.slice('/api'.length)}`, ownEndpoint: true }
    }
  } catch {
    /* use as given */
  }
  return { url, ownEndpoint: false }
}

export function uploadFile(
  target: UploadTargetInfo,
  file: File,
  accessToken: string | null,
  onProgress: (percent: number) => void,
  signal?: AbortSignal,
): Promise<void> {
  return new Promise((resolve, reject) => {
    const { url, ownEndpoint } = resolveTarget(target.url)
    const xhr = new XMLHttpRequest()
    xhr.open(target.method.toUpperCase(), url)
    for (const [name, value] of Object.entries(asStringRecord(target.headers))) {
      xhr.setRequestHeader(name, value)
    }
    if (ownEndpoint && accessToken) xhr.setRequestHeader('Authorization', `Bearer ${accessToken}`)
    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable) onProgress(Math.round((event.loaded / event.total) * 100))
    }
    xhr.onload = () =>
      xhr.status >= 200 && xhr.status < 300
        ? resolve()
        : reject(new Error(`Upload failed (${xhr.status})`))
    xhr.onerror = () => reject(new Error('Upload failed: network error'))
    xhr.onabort = () => reject(new Error('Upload cancelled'))
    signal?.addEventListener('abort', () => xhr.abort())

    if (target.method.toUpperCase() === 'POST') {
      const form = new FormData()
      for (const [name, value] of Object.entries(asStringRecord(target.fields)))
        form.append(name, value)
      form.append('file', file)
      xhr.send(form)
    } else {
      xhr.send(file)
    }
  })
}
