import { memo } from 'react'
import ReactMarkdown, { type Components } from 'react-markdown'
import rehypeKatex from 'rehype-katex'
import remarkGfm from 'remark-gfm'
import remarkMath from 'remark-math'

import { CodeBlock } from '@/features/chat/components/CodeBlock'

/** Model output is untrusted: raw HTML is never rendered (skipHtml, no rehype-raw),
 * react-markdown drops unsafe URLs (javascript:, data:), links open in a new tab without
 * referrer, and images are shown as links instead of being fetched. */
const components: Components = {
  pre: ({ children }) => <>{children}</>,
  code: ({ className, children }) => {
    const text = String(children ?? '')
    const language = /language-([\w+#-]+)/.exec(className ?? '')?.[1] ?? null
    const isBlock = language !== null || text.includes('\n')
    if (!isBlock) return <code>{children}</code>
    return <CodeBlock language={language} code={text.replace(/\n$/, '')} />
  },
  a: ({ href, children }) => (
    <a href={href} target="_blank" rel="noopener noreferrer nofollow">
      {children}
    </a>
  ),
  img: ({ src, alt }) =>
    typeof src === 'string' ? (
      <a href={src} target="_blank" rel="noopener noreferrer nofollow">
        {alt || 'image'}
      </a>
    ) : null,
  table: ({ children }) => (
    <div className="overflow-x-auto">
      <table>{children}</table>
    </div>
  ),
}

function MarkdownRendererBase({ content }: { content: string }) {
  return (
    <div className="prose-chat">
      <ReactMarkdown
        skipHtml
        remarkPlugins={[remarkGfm, [remarkMath, { singleDollarTextMath: false }]]}
        rehypePlugins={[[rehypeKatex, { throwOnError: false, strict: 'ignore', trust: false }]]}
        components={components}
      >
        {content}
      </ReactMarkdown>
    </div>
  )
}

const MarkdownRenderer = memo(MarkdownRendererBase)
export default MarkdownRenderer
