import { fireEvent, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import { DataTable, type TableColumn } from '@/components/common/DataTable'
import { EmptyState, ErrorState } from '@/components/common/EmptyState'
import { ChatInput } from '@/features/chat/components/ChatInput'
import { FileUploader } from '@/features/documents/components/FileUploader'

interface Row {
  id: string
  name: string
  size: number
}
const columns: TableColumn<Row>[] = [
  { id: 'name', header: 'Name', accessorFn: (r) => r.name },
  { id: 'size', header: 'Size', accessorFn: (r) => r.size },
]

describe('DataTable', () => {
  const rows: Row[] = [
    { id: '1', name: 'beta', size: 2 },
    { id: '2', name: 'alpha', size: 10 },
  ]

  it('renders rows and sorts the loaded page', async () => {
    render(<DataTable columns={columns} data={rows} getRowId={(r) => r.id} />)
    const firstCell = () => screen.getAllByRole('row')[1]?.querySelector('td')?.textContent
    expect(firstCell()).toBe('beta')
    await userEvent.click(screen.getByRole('button', { name: /Name/ }))
    expect(firstCell()).toBe('alpha')
  })

  it('shows loading, empty and error states', () => {
    const { rerender } = render(<DataTable columns={columns} data={[]} loading />)
    expect(screen.getByLabelText('Loading')).toBeInTheDocument()
    rerender(<DataTable columns={columns} data={[]} emptyTitle="Nothing yet" />)
    expect(screen.getByText('Nothing yet')).toBeInTheDocument()
    const retry = vi.fn()
    rerender(<DataTable columns={columns} data={[]} error={new Error('Boom')} onRetry={retry} />)
    expect(screen.getByRole('alert')).toHaveTextContent('Boom')
    fireEvent.click(screen.getByRole('button', { name: 'Try again' }))
    expect(retry).toHaveBeenCalled()
  })

  it('paginates through the server total', async () => {
    const onChange = vi.fn()
    render(
      <DataTable
        columns={columns}
        data={rows}
        pagination={{ offset: 0, limit: 2, total: 5, onChange }}
      />,
    )
    expect(screen.getByText('1–2 of 5')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Previous page' })).toBeDisabled()
    await userEvent.click(screen.getByRole('button', { name: 'Next page' }))
    expect(onChange).toHaveBeenCalledWith(2)
  })
})

describe('EmptyState / ErrorState', () => {
  it('render their messages', () => {
    render(
      <>
        <EmptyState title="No documents" description="Upload one" />
        <ErrorState error={new Error('Server down')} />
      </>,
    )
    expect(screen.getByText('No documents')).toBeInTheDocument()
    expect(screen.getByRole('alert')).toHaveTextContent('Server down')
  })
})

describe('ChatInput', () => {
  it('sends on Enter, adds lines with Shift+Enter', async () => {
    const onSend = vi.fn()
    render(<ChatInput onSend={onSend} onStop={vi.fn()} streaming={false} />)
    const box = screen.getByLabelText('Message')
    await userEvent.type(box, 'first line{Shift>}{Enter}{/Shift}second')
    expect(onSend).not.toHaveBeenCalled()
    await userEvent.type(box, '{Enter}')
    expect(onSend).toHaveBeenCalledWith('first line\nsecond')
    expect(box).toHaveValue('')
  })

  it('offers Stop while a reply streams', async () => {
    const onStop = vi.fn()
    render(<ChatInput onSend={vi.fn()} onStop={onStop} streaming />)
    expect(screen.queryByRole('button', { name: 'Send message' })).not.toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Stop generating' }))
    expect(onStop).toHaveBeenCalled()
  })

  it('explains why sending is disabled', () => {
    render(
      <ChatInput
        onSend={vi.fn()}
        onStop={vi.fn()}
        streaming={false}
        disabled
        disabledReason="No messages left"
      />,
    )
    expect(screen.getByLabelText('Message')).toHaveAttribute('placeholder', 'No messages left')
  })
})

describe('FileUploader', () => {
  it('passes dropped files and shows upload errors', () => {
    const onFiles = vi.fn()
    const file = new File(['x'], 'a.pdf', { type: 'application/pdf' })
    const { rerender } = render(<FileUploader onFiles={onFiles} items={[]} maxFileSizeMb={10} />)
    fireEvent.drop(screen.getByRole('button', { name: 'Upload documents' }), {
      dataTransfer: { files: [file] },
    })
    expect(onFiles).toHaveBeenCalledWith([file])
    rerender(
      <FileUploader
        onFiles={onFiles}
        maxFileSizeMb={10}
        items={[
          {
            key: 'k',
            fileName: 'x.exe',
            progress: 0,
            status: 'error',
            error: 'x.exe: unsupported type',
          },
        ]}
      />,
    )
    expect(screen.getByText('x.exe: unsupported type')).toBeInTheDocument()
    expect(screen.getByText(/up to 10 MB each/)).toBeInTheDocument()
  })

  it('is disabled when the plan has no uploads', () => {
    const onFiles = vi.fn()
    render(<FileUploader onFiles={onFiles} items={[]} disabled disabledReason="Not in your plan" />)
    const zone = screen.getByRole('button', { name: 'Upload documents' })
    expect(zone).toHaveAttribute('aria-disabled', 'true')
    fireEvent.drop(zone, { dataTransfer: { files: [new File(['x'], 'a.pdf')] } })
    expect(onFiles).not.toHaveBeenCalled()
  })
})
