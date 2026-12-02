import { useApolloClient, useMutation, useQuery } from '@apollo/client/react'
import { FileText, RotateCw, Trash2 } from 'lucide-react'
import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { toast } from 'sonner'

import { ConfirmDialog } from '@/components/common/ConfirmDialog'
import { DataTable, type TableColumn } from '@/components/common/DataTable'
import { PageHeader, StatCard } from '@/components/common/PageHeader'
import { Button } from '@/components/ui/Button'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/Select'
import { PAGE_SIZE, ROUTES } from '@/config/constants'
import { DocumentProgressCell } from '@/features/documents/components/DocumentProgressCell'
import { FileUploader } from '@/features/documents/components/FileUploader'
import { useDocumentUpload } from '@/features/documents/hooks/useDocumentUpload'
import type {
  DocumentFieldsFragment,
  DocumentSort,
  DocumentStatus,
} from '@/graphql/generated/graphql'
import { DeleteDocumentMutation, RetryDocumentMutation } from '@/graphql/mutations'
import { DocumentsCsvQuery, DocumentsQuery, EntitlementsQuery } from '@/graphql/queries'
import { useDebounce } from '@/hooks/useDebounce'
import { downloadBlob } from '@/utils/csv'
import { errorMessage } from '@/utils/errors'
import { formatBytes, formatDate, formatNumber } from '@/utils/format'

const STATUSES: (DocumentStatus | 'ALL')[] = [
  'ALL',
  'READY',
  'PROCESSING',
  'PENDING',
  'FAILED',
  'QUARANTINED',
]

export default function DocumentsPage() {
  const client = useApolloClient()
  const [search, setSearch] = useState('')
  const [status, setStatus] = useState<DocumentStatus | 'ALL'>('ALL')
  const [sortBy, setSortBy] = useState<DocumentSort>('CREATED_AT')
  const [offset, setOffset] = useState(0)
  const debounced = useDebounce(search.trim())
  const entitlements = useQuery(EntitlementsQuery)
  const plan = entitlements.data?.entitlements
  const { data, loading, error, refetch } = useQuery(DocumentsQuery, {
    variables: {
      search: debounced || null,
      status: status === 'ALL' ? null : [status],
      sortBy,
      descending: sortBy !== 'FILE_NAME',
      offset,
      limit: PAGE_SIZE,
    },
  })
  const uploader = useDocumentUpload(plan?.maxFileSizeMb)
  const refetchQueries = [DocumentsQuery, EntitlementsQuery]
  const [remove] = useMutation(DeleteDocumentMutation, { refetchQueries })
  const [retry] = useMutation(RetryDocumentMutation, { refetchQueries })

  const total = data?.documents.total ?? 0
  const uploadDisabled = plan ? !plan.documentUploadEnabled : false

  const columns = useMemo<TableColumn<DocumentFieldsFragment>[]>(
    () => [
      {
        id: 'name',
        header: 'Name',
        accessorFn: (d) => d.fileName,
        cell: ({ row }) => (
          <div className="flex max-w-xs items-center gap-2">
            <FileText className="size-4 shrink-0 text-muted-foreground" />
            <span className="truncate" title={row.original.fileName}>
              {row.original.fileName}
            </span>
          </div>
        ),
      },
      {
        id: 'status',
        header: 'Status',
        enableSorting: false,
        cell: ({ row }) => (
          <DocumentProgressCell
            id={row.original.id}
            status={row.original.status}
            stage={row.original.stage}
            progress={row.original.progress}
            errorMessage={row.original.errorMessage}
          />
        ),
      },
      {
        id: 'size',
        header: 'Size',
        accessorFn: (d) => d.sizeBytes,
        cell: ({ row }) => formatBytes(row.original.sizeBytes),
      },
      {
        id: 'pages',
        header: 'Pages',
        accessorFn: (d) => d.pageCount ?? 0,
        cell: ({ row }) => formatNumber(row.original.pageCount),
      },
      {
        id: 'created',
        header: 'Uploaded',
        accessorFn: (d) => d.createdAt,
        cell: ({ row }) => formatDate(row.original.createdAt),
      },
      {
        id: 'actions',
        header: '',
        enableSorting: false,
        cell: ({ row }) => {
          const d = row.original
          return (
            <div className="flex justify-end gap-1">
              {d.status === 'FAILED' ? (
                <Button
                  variant="ghost"
                  size="icon"
                  aria-label={`Retry processing ${d.fileName}`}
                  onClick={() =>
                    retry({ variables: { id: d.id } }).then(
                      () => toast.success('Processing restarted'),
                      (e: unknown) => toast.error(errorMessage(e)),
                    )
                  }
                >
                  <RotateCw />
                </Button>
              ) : null}
              <ConfirmDialog
                trigger={
                  <Button variant="ghost" size="icon" aria-label={`Delete ${d.fileName}`}>
                    <Trash2 />
                  </Button>
                }
                title="Delete document?"
                description={`"${d.fileName}" will be removed from your documents and from every conversation. Existing citations keep their excerpts.`}
                confirmLabel="Delete"
                destructive
                onConfirm={() =>
                  remove({ variables: { id: d.id } }).then(
                    () => toast.success('Document deleted'),
                    (e: unknown) => toast.error(errorMessage(e)),
                  )
                }
              />
            </div>
          )
        },
      },
    ],
    [remove, retry],
  )

  const exportCsv = async () => {
    try {
      const result = await client.query({ query: DocumentsCsvQuery, fetchPolicy: 'network-only' })
      if (result.data) {
        downloadBlob(new Blob([result.data.documentsCsv], { type: 'text/csv' }), 'documents.csv')
      }
    } catch (e) {
      toast.error(errorMessage(e))
    }
  }

  return (
    <div>
      <PageHeader
        title="Documents"
        description="Upload files to ask questions about them in your chats."
      />
      {plan ? (
        <div className="mb-6 grid gap-3 sm:grid-cols-3">
          <StatCard
            label="Documents"
            value={`${formatNumber(total)} / ${formatNumber(plan.maxDocuments)}`}
            hint="On your plan"
          />
          <StatCard label="Max file size" value={`${plan.maxFileSizeMb} MB`} />
          <StatCard
            label="Document chat"
            value={plan.ragEnabled ? 'Included' : 'Not included'}
            hint={
              plan.ragEnabled ? undefined : (
                <Link to={ROUTES.pricing} className="underline">
                  Upgrade to enable
                </Link>
              )
            }
          />
        </div>
      ) : null}
      <div className="mb-8">
        <FileUploader
          onFiles={(files) => void uploader.upload(files)}
          items={uploader.items}
          maxFileSizeMb={plan?.maxFileSizeMb}
          disabled={uploadDisabled}
          disabledReason="Document uploads aren’t included in your plan"
          onClear={uploader.clearFinished}
        />
      </div>
      <DataTable
        columns={columns}
        data={data?.documents.items ?? []}
        loading={loading}
        error={error}
        onRetry={() => void refetch()}
        getRowId={(d) => d.id}
        search={{
          value: search,
          onChange: (v) => {
            setSearch(v)
            setOffset(0)
          },
          placeholder: 'Search documents',
        }}
        toolbar={
          <>
            <Select
              value={status}
              onValueChange={(v) => {
                setStatus(v as DocumentStatus | 'ALL')
                setOffset(0)
              }}
            >
              <SelectTrigger className="w-40" aria-label="Status">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {STATUSES.map((s) => (
                  <SelectItem key={s} value={s}>
                    {s === 'ALL' ? 'All statuses' : s.charAt(0) + s.slice(1).toLowerCase()}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
            <Select value={sortBy} onValueChange={(v) => setSortBy(v as DocumentSort)}>
              <SelectTrigger className="w-36" aria-label="Sort by">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="CREATED_AT">Newest</SelectItem>
                <SelectItem value="FILE_NAME">Name</SelectItem>
                <SelectItem value="SIZE">Largest</SelectItem>
              </SelectContent>
            </Select>
          </>
        }
        onExport={() => void exportCsv()}
        emptyTitle="No documents yet"
        emptyDescription="Upload a PDF, Word, text, CSV or Markdown file to get started."
        pagination={{ offset, limit: PAGE_SIZE, total, onChange: setOffset }}
      />
    </div>
  )
}
