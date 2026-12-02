import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { TooltipProvider } from '@/components/ui/tooltip'
import { AssistantMessage } from '@/features/chat/components/AssistantMessage'
import MarkdownRenderer from '@/features/chat/components/MarkdownRenderer'

describe('assistant markdown', () => {
  it('renders formatting, tables, code and math', async () => {
    const md = [
      '**bold** text',
      '',
      '| a | b |',
      '|---|---|',
      '| 1 | 2 |',
      '',
      '```python',
      'print("hi")',
      '```',
      '',
      '$$x^2$$',
    ].join('\n')
    const { container } = render(<MarkdownRenderer content={md} />)
    expect(screen.getByText('bold').tagName).toBe('STRONG')
    expect(screen.getByRole('table')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Copy code' })).toBeInTheDocument()
    expect(screen.getByText('python')).toBeInTheDocument()
    expect(container.querySelector('.katex')).not.toBeNull()
  })

  it('never renders model-supplied HTML or script URLs', () => {
    const md = [
      '<script>window.hacked = true</script>',
      '<img src=x onerror="window.hacked = true">',
      '[click](javascript:alert(1))',
      '![tracker](https://evil.example/pixel.png)',
    ].join('\n\n')
    const { container } = render(<MarkdownRenderer content={md} />)
    expect(container.querySelector('script')).toBeNull()
    expect(container.querySelector('img')).toBeNull()
    const link = screen.getByText('click').closest('a')
    expect(link?.getAttribute('href') ?? '').not.toMatch(/javascript:/i)
    const pixel = screen.getByText('tracker').closest('a')
    expect(pixel).toHaveAttribute('rel', 'noopener noreferrer nofollow')
    expect((window as unknown as { hacked?: boolean }).hacked).toBeUndefined()
  })
})

describe('streaming message', () => {
  it('shows a typing indicator before the first token, then the text', async () => {
    const { rerender } = render(
      <TooltipProvider>
        <AssistantMessage content="" status="LIVE" />
      </TooltipProvider>,
    )
    expect(screen.getByRole('status', { name: 'Assistant is typing' })).toBeInTheDocument()
    rerender(
      <TooltipProvider>
        <AssistantMessage content="Hello **there**" status="LIVE" />
      </TooltipProvider>,
    )
    expect(await screen.findByText('there')).toBeInTheDocument()
    expect(screen.queryByRole('status', { name: 'Assistant is typing' })).not.toBeInTheDocument()
  })

  it('shows the error with a retry action', () => {
    let retried = false
    render(
      <TooltipProvider>
        <AssistantMessage
          content=""
          status="FAILED"
          errorMessage="Model overloaded"
          onRetry={() => (retried = true)}
        />
      </TooltipProvider>,
    )
    expect(screen.getByRole('alert')).toHaveTextContent('Model overloaded')
    screen.getByRole('button', { name: 'Retry' }).click()
    expect(retried).toBe(true)
  })
})
