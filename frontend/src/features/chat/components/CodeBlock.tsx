import { Check, Copy } from 'lucide-react'
import PrismAsyncLight from 'react-syntax-highlighter/dist/esm/prism-async-light'
import oneDark from 'react-syntax-highlighter/dist/esm/styles/prism/one-dark'
import oneLight from 'react-syntax-highlighter/dist/esm/styles/prism/one-light'

import { Button } from '@/components/ui/Button'
import { useCopy } from '@/hooks/useCopy'
import { useTheme } from '@/hooks/useTheme'

/** A fenced code block: language label, copy button, syntax highlighting (languages are
 * loaded on demand). The code is only displayed, never run. */
export function CodeBlock({ language, code }: { language: string | null; code: string }) {
  const { resolved } = useTheme()
  const { copied, copy } = useCopy()
  return (
    <div className="group/code overflow-hidden rounded-lg border bg-muted/40">
      <div className="flex items-center justify-between border-b bg-muted/60 px-3 py-1 text-xs text-muted-foreground">
        <span>{language || 'text'}</span>
        <Button
          variant="ghost"
          size="sm"
          className="h-7 gap-1 px-2 text-xs"
          onClick={() => void copy(code)}
          aria-label="Copy code"
        >
          {copied ? <Check className="size-3.5" /> : <Copy className="size-3.5" />}
          {copied ? 'Copied' : 'Copy'}
        </Button>
      </div>
      <PrismAsyncLight
        language={language ?? 'text'}
        style={resolved === 'dark' ? oneDark : oneLight}
        customStyle={{
          margin: 0,
          padding: '0.875rem 1rem',
          background: 'transparent',
          fontSize: '0.85rem',
        }}
        codeTagProps={{ style: { fontFamily: 'ui-monospace, SFMono-Regular, Menlo, monospace' } }}
        wrapLongLines={false}
      >
        {code}
      </PrismAsyncLight>
    </div>
  )
}
