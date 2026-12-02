import {
  createSortedRowModel,
  rowSortingFeature,
  sortFn_alphanumeric,
  sortFn_basic,
  sortFn_datetime,
  sortFn_text,
  tableFeatures,
  useTable,
  type ColumnDef,
  type RowData,
  type SortingState,
} from '@tanstack/react-table'
import {
  ArrowDown,
  ArrowUp,
  ArrowUpDown,
  ChevronLeft,
  ChevronRight,
  Download,
  Search,
} from 'lucide-react'
import { useState, type ReactNode } from 'react'

import { EmptyState, ErrorState } from '@/components/common/EmptyState'
import { ListSkeleton } from '@/components/common/Loader'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'

/** Features shared by every table: client-side sorting of the loaded page (lists are
 * paginated, searched and filtered by the server). */
const tableFeatureSet = tableFeatures({
  rowSortingFeature,
  sortedRowModel: createSortedRowModel(),
  sortFns: {
    alphanumeric: sortFn_alphanumeric,
    basic: sortFn_basic,
    datetime: sortFn_datetime,
    text: sortFn_text,
  },
})

export type TableColumn<T extends RowData> = ColumnDef<typeof tableFeatureSet, T>

export interface Pagination {
  offset: number
  limit: number
  total: number
  onChange: (offset: number) => void
}

interface DataTableProps<T extends RowData> {
  columns: TableColumn<T>[]
  data: T[]
  loading?: boolean
  error?: unknown
  onRetry?: () => void
  pagination?: Pagination
  search?: { value: string; onChange: (value: string) => void; placeholder?: string }
  toolbar?: ReactNode
  emptyTitle?: string
  emptyDescription?: ReactNode
  onExport?: () => void
  getRowId?: (row: T) => string
}

export function DataTable<T extends RowData>({
  columns,
  data,
  loading,
  error,
  onRetry,
  pagination,
  search,
  toolbar,
  emptyTitle = 'Nothing here yet',
  emptyDescription,
  onExport,
  getRowId,
}: DataTableProps<T>) {
  const [sorting, setSorting] = useState<SortingState>([])
  const table = useTable({
    features: tableFeatureSet,
    columns,
    data,
    state: { sorting },
    onSortingChange: setSorting,
    getRowId: getRowId ? (row: T) => getRowId(row) : undefined,
  })

  const showSkeleton = loading && data.length === 0
  const rows = table.getRowModel().rows

  return (
    <div className="space-y-3">
      {search || toolbar || onExport ? (
        <div className="flex flex-col gap-2 sm:flex-row sm:items-center">
          {search ? (
            <div className="relative sm:max-w-xs sm:flex-1">
              <Search className="pointer-events-none absolute top-2.5 left-2.5 size-4 text-muted-foreground" />
              <Input
                type="search"
                value={search.value}
                onChange={(e) => search.onChange(e.target.value)}
                placeholder={search.placeholder ?? 'Search'}
                aria-label={search.placeholder ?? 'Search'}
                className="pl-8"
              />
            </div>
          ) : null}
          <div className="flex flex-1 flex-wrap items-center gap-2">{toolbar}</div>
          {onExport ? (
            <Button variant="outline" size="sm" onClick={onExport} disabled={!data.length}>
              <Download /> Export CSV
            </Button>
          ) : null}
        </div>
      ) : null}

      {error && !data.length ? (
        <ErrorState error={error} onRetry={onRetry} />
      ) : showSkeleton ? (
        <ListSkeleton rows={6} />
      ) : !rows.length ? (
        <EmptyState title={emptyTitle} description={emptyDescription} />
      ) : (
        <div className="overflow-x-auto rounded-lg border">
          <Table>
            <TableHeader>
              {table.getHeaderGroups().map((group) => (
                <TableRow key={group.id}>
                  {group.headers.map((header) => {
                    const sorted = header.column.getIsSorted()
                    const canSort = header.column.getCanSort()
                    return (
                      <TableHead
                        key={header.id}
                        aria-sort={
                          sorted === 'asc'
                            ? 'ascending'
                            : sorted === 'desc'
                              ? 'descending'
                              : undefined
                        }
                      >
                        {header.isPlaceholder ? null : canSort ? (
                          <button
                            type="button"
                            className="inline-flex items-center gap-1 hover:text-foreground"
                            onClick={header.column.getToggleSortingHandler()}
                          >
                            <table.FlexRender header={header} />
                            {sorted === 'asc' ? (
                              <ArrowUp className="size-3" />
                            ) : sorted === 'desc' ? (
                              <ArrowDown className="size-3" />
                            ) : (
                              <ArrowUpDown className="size-3 opacity-40" />
                            )}
                          </button>
                        ) : (
                          <table.FlexRender header={header} />
                        )}
                      </TableHead>
                    )
                  })}
                </TableRow>
              ))}
            </TableHeader>
            <TableBody className={loading ? 'opacity-60' : undefined}>
              {rows.map((row) => (
                <TableRow key={row.id}>
                  {row.getAllCells().map((cell) => (
                    <TableCell key={cell.id} className="align-top">
                      <table.FlexRender cell={cell} />
                    </TableCell>
                  ))}
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      )}

      {pagination && pagination.total > 0 ? <PaginationBar {...pagination} /> : null}
    </div>
  )
}

export function PaginationBar({ offset, limit, total, onChange }: Pagination) {
  const from = Math.min(offset + 1, total)
  const to = Math.min(offset + limit, total)
  return (
    <nav className="flex items-center justify-between text-sm" aria-label="Pagination">
      <span className="text-muted-foreground">
        {from}–{to} of {total}
      </span>
      <div className="flex gap-1">
        <Button
          variant="outline"
          size="sm"
          onClick={() => onChange(Math.max(offset - limit, 0))}
          disabled={offset === 0}
          aria-label="Previous page"
        >
          <ChevronLeft />
        </Button>
        <Button
          variant="outline"
          size="sm"
          onClick={() => onChange(offset + limit)}
          disabled={offset + limit >= total}
          aria-label="Next page"
        >
          <ChevronRight />
        </Button>
      </div>
    </nav>
  )
}
