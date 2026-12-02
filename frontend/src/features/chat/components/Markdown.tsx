import { lazy, Suspense } from 'react'

const MarkdownRenderer = lazy(() => import('@/features/chat/components/MarkdownRenderer'))

export function Markdown({ content }: { content: string }) {
  return (
    <Suspense fallback={<p className="whitespace-pre-wrap">{content}</p>}>
      <MarkdownRenderer content={content} />
    </Suspense>
  )
}
