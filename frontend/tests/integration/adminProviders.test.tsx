import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'

const toast = vi.hoisted(() =>
  Object.assign(vi.fn(), { success: vi.fn(), error: vi.fn(), info: vi.fn(), message: vi.fn() }),
)
vi.mock('sonner', () => ({ toast, Toaster: () => null }))

import ProvidersPage from '@/features/admin/providers/ProvidersPage'
import type { LlmProvidersQuery } from '@/graphql/generated/graphql'

import { GqlError, PENDING, renderWithGraphQL } from '../apollo'
import { signInAs } from '../utils'

type Provider = LlmProvidersQuery['llmProviders'][number]

const provider = (id: string, name: string, extra: Partial<Provider> = {}): Provider => ({
  id,
  name,
  displayName: name.charAt(0).toUpperCase() + name.slice(1),
  isActive: true,
  configured: true,
  modelCount: 0,
  createdAt: '2026-01-01T00:00:00Z',
  ...extra,
})

const providersData = (items: Provider[]): LlmProvidersQuery => ({ llmProviders: items })

describe('admin LLM providers page', () => {
  beforeEach(() => {
    toast.success.mockReset()
    toast.error.mockReset()
    signInAs({ role: 'super_admin', permissions: ['*'] })
  })

  it('shows a loading skeleton', () => {
    renderWithGraphQL(<ProvidersPage />, { handlers: { LlmProviders: () => PENDING } })
    expect(screen.getByRole('heading', { name: 'LLM providers' })).toBeInTheDocument()
    expect(screen.getByLabelText('Loading')).toBeInTheDocument()
  })

  it('shows the error and retries', async () => {
    let fail = true
    renderWithGraphQL(<ProvidersPage />, {
      handlers: {
        LlmProviders: () =>
          fail ? new GqlError('Provider list unavailable') : providersData([provider('p1', 'openai')]),
      },
    })
    expect(await screen.findByRole('alert')).toHaveTextContent('Provider list unavailable')
    fail = false
    await userEvent.click(screen.getByRole('button', { name: 'Try again' }))
    expect(await screen.findByText('Openai')).toBeInTheDocument()
  })

  it('shows an empty state', async () => {
    renderWithGraphQL(<ProvidersPage />, { handlers: { LlmProviders: providersData([]) } })
    expect(await screen.findByText('Nothing here yet')).toBeInTheDocument()
  })

  it('lists providers with key status and only lets unused ones be deleted', async () => {
    renderWithGraphQL(<ProvidersPage />, {
      handlers: {
        LlmProviders: providersData([
          provider('p1', 'openai', { modelCount: 3 }),
          provider('p2', 'gemini', { configured: false, isActive: false }),
        ]),
      },
    })
    expect(await screen.findByText('Openai')).toBeInTheDocument()
    expect(screen.getByText('gemini')).toBeInTheDocument()
    expect(screen.getByText('3')).toBeInTheDocument()
    expect(screen.getByText('Active')).toBeInTheDocument()
    expect(screen.getByText('Pending')).toBeInTheDocument()
    expect(screen.getByRole('switch', { name: 'Enable Openai' })).toBeChecked()
    expect(screen.getByRole('switch', { name: 'Enable Gemini' })).not.toBeChecked()
    expect(screen.queryByRole('button', { name: 'Delete Openai' })).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Delete Gemini' })).toBeInTheDocument()
  })

  it('enables and disables a provider', async () => {
    const update = vi.fn((v: Record<string, unknown>) => ({
      updateLlmProvider: { id: v.id, isActive: true, displayName: 'Gemini' },
    }))
    renderWithGraphQL(<ProvidersPage />, {
      handlers: {
        LlmProviders: providersData([
          provider('p1', 'openai'),
          provider('p2', 'gemini', { isActive: false }),
        ]),
        UpdateProvider: update,
      },
    })
    await userEvent.click(await screen.findByRole('switch', { name: 'Enable Gemini' }))
    await waitFor(() => expect(toast.success).toHaveBeenCalledWith('Provider enabled'))
    expect(update).toHaveBeenCalledWith({ id: 'p2', input: { isActive: true } })
    await userEvent.click(screen.getByRole('switch', { name: 'Enable Openai' }))
    await waitFor(() => expect(toast.success).toHaveBeenCalledWith('Provider disabled'))
    expect(update).toHaveBeenLastCalledWith({ id: 'p1', input: { isActive: false } })
  })

  it('adds a provider with a valid identifier', async () => {
    const create = vi.fn(() => ({ createLlmProvider: { id: 'p9' } }))
    renderWithGraphQL(<ProvidersPage />, {
      handlers: { LlmProviders: providersData([]), CreateProvider: create },
    })
    await userEvent.click(await screen.findByRole('button', { name: /Add provider/ }))
    const dialog = await screen.findByRole('dialog', { name: 'Add provider' })
    const save = within(dialog).getByRole('button', { name: 'Save' })
    await userEvent.type(within(dialog).getByLabelText('Identifier'), 'Mistral')
    expect(within(dialog).getByLabelText('Identifier')).toHaveValue('mistral')
    expect(save).toBeDisabled()
    await userEvent.type(within(dialog).getByLabelText('Display name'), ' Mistral AI ')
    expect(save).toBeEnabled()
    await userEvent.click(save)
    await waitFor(() => expect(toast.success).toHaveBeenCalledWith('Provider added'))
    expect(create).toHaveBeenCalledWith({
      input: { name: 'mistral', displayName: 'Mistral AI', isActive: true },
    })
  })

  it('rejects identifiers that are not lowercase slugs', async () => {
    renderWithGraphQL(<ProvidersPage />, { handlers: { LlmProviders: providersData([]) } })
    await userEvent.click(await screen.findByRole('button', { name: /Add provider/ }))
    const dialog = await screen.findByRole('dialog')
    await userEvent.type(within(dialog).getByLabelText('Identifier'), '1bad name')
    await userEvent.type(within(dialog).getByLabelText('Display name'), 'Bad')
    expect(within(dialog).getByRole('button', { name: 'Save' })).toBeDisabled()
  })

  it('deletes an unused provider and reports failures', async () => {
    const remove = vi
      .fn()
      .mockReturnValueOnce(new GqlError('Provider has models'))
      .mockReturnValueOnce({ deleteLlmProvider: { success: true } })
    renderWithGraphQL(<ProvidersPage />, {
      handlers: { LlmProviders: providersData([provider('p2', 'gemini')]), DeleteProvider: remove },
    })
    await userEvent.click(await screen.findByRole('button', { name: 'Delete Gemini' }))
    let confirm = await screen.findByRole('alertdialog')
    expect(confirm).toHaveTextContent('Delete Gemini?')
    await userEvent.click(within(confirm).getByRole('button', { name: 'Delete' }))
    await waitFor(() => expect(toast.error).toHaveBeenCalledWith('Provider has models'))
    await waitFor(() => expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument())
    await userEvent.click(screen.getByRole('button', { name: 'Delete Gemini' }))
    confirm = await screen.findByRole('alertdialog')
    await userEvent.click(within(confirm).getByRole('button', { name: 'Delete' }))
    await waitFor(() => expect(toast.success).toHaveBeenCalledWith('Provider deleted'))
    expect(remove).toHaveBeenLastCalledWith({ id: 'p2' })
  })
})
