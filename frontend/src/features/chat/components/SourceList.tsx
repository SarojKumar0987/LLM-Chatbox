import { FileText } from 'lucide-react'

import { Popover, PopoverContent, PopoverTrigger } from '@/components/ui/popover'

export interface Citation {
  key: string
  index: number
  fileName: string | null
  pageStart: number | null
  pageEnd: number | null
  snippet: string | null
}

function pages(c: Citation): string {
  if (c.pageStart === null) return ''
  return c.pageEnd !== null && c.pageEnd !== c.pageStart
    ? ` · pp. ${c.pageStart}–${c.pageEnd}`
    : ` · p. ${c.pageStart}`
}

export function SourceList({ sources }: { sources: Citation[] }) {
  if (!sources.length) return null
  return (
    <div className="mt-3 flex flex-wrap gap-1.5" aria-label="Sources">
      {sources.map((s) => (
        <Popover key={s.key}>
          <PopoverTrigger asChild>
            <button
              type="button"
              className="inline-flex max-w-64 items-center gap-1 rounded-full border px-2.5 py-0.5 text-xs text-muted-foreground hover:bg-accent hover:text-foreground"
            >
              <FileText className="size-3 shrink-0" />
              <span className="truncate">
                [{s.index}] {s.fileName ?? 'Deleted document'}
                {pages(s)}
              </span>
            </button>
          </PopoverTrigger>
          <PopoverContent className="w-80 text-sm">
            <p className="mb-1 font-medium">
              {s.fileName ?? 'Deleted document'}
              {pages(s)}
            </p>
            <p className="text-muted-foreground whitespace-pre-wrap">
              {s.snippet || 'No excerpt saved.'}
            </p>
          </PopoverContent>
        </Popover>
      ))}
    </div>
  )
}
