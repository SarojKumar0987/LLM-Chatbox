import { useMutation } from '@apollo/client/react'
import { useCallback, useState } from 'react'

import { validateFile, sha256Hex, uploadFile } from '@/features/documents/utils/upload'
import {
  CompleteDocumentUploadMutation,
  InitializeDocumentUploadMutation,
} from '@/graphql/mutations'
import { DocumentsQuery, EntitlementsQuery } from '@/graphql/queries'
import { getAccessToken } from '@/graphql/session'
import { errorMessage } from '@/utils/errors'

export interface UploadItem {
  key: string
  fileName: string
  progress: number
  status: 'hashing' | 'uploading' | 'verifying' | 'done' | 'error'
  error?: string
}

export function useDocumentUpload(maxFileSizeMb: number | null | undefined) {
  const [items, setItems] = useState<UploadItem[]>([])
  const [initialize] = useMutation(InitializeDocumentUploadMutation)
  const [complete] = useMutation(CompleteDocumentUploadMutation, {
    refetchQueries: [DocumentsQuery, EntitlementsQuery],
  })

  const update = (key: string, patch: Partial<UploadItem>) =>
    setItems((list) => list.map((item) => (item.key === key ? { ...item, ...patch } : item)))

  const uploadOne = useCallback(
    async (file: File) => {
      const key = `${file.name}-${file.size}-${crypto.randomUUID()}`
      const invalid = validateFile(file, maxFileSizeMb)
      setItems((list) => [
        ...list,
        invalid
          ? { key, fileName: file.name, progress: 0, status: 'error', error: invalid }
          : { key, fileName: file.name, progress: 0, status: 'hashing' },
      ])
      if (invalid) return
      try {
        const sha256 = await sha256Hex(file)
        const result = await initialize({
          variables: {
            input: {
              fileName: file.name,
              contentType: file.type || null,
              sizeBytes: file.size,
              sha256,
            },
          },
        })
        const target = result.data?.initializeDocumentUpload
        if (!target) throw new Error('Upload could not start')
        update(key, { status: 'uploading' })
        await uploadFile(target, file, await getAccessToken(), (progress) =>
          update(key, { progress }),
        )
        update(key, { status: 'verifying', progress: 100 })
        await complete({ variables: { documentId: target.documentId } })
        update(key, { status: 'done' })
      } catch (error) {
        update(key, { status: 'error', error: `${file.name}: ${errorMessage(error)}` })
      }
    },
    [complete, initialize, maxFileSizeMb],
  )

  const upload = useCallback(
    async (files: File[]) => {
      const queue = [...files]
      const workers = Array.from({ length: Math.min(3, queue.length) }, async () => {
        for (let file = queue.shift(); file; file = queue.shift()) await uploadOne(file)
      })
      await Promise.all(workers)
    },
    [uploadOne],
  )

  const clearFinished = () =>
    setItems((list) => list.filter((i) => i.status !== 'done' && i.status !== 'error'))

  return { items, upload, clearFinished }
}
