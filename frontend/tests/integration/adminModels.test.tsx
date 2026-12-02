import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'

const toast = vi.hoisted(() =>
  Object.assign(vi.fn(), { success: vi.fn(), error: vi.fn(), info: vi.fn(), message: vi.fn() }),
)
vi.mock('sonner', () => ({ toast, Toaster: () => null }))

import ModelsPage from '@/features/admin/models/ModelsPage'
import type { AdminModelsQuery, LlmProvidersQuery } from '@/graphql/generated/graphql'

import { callsTo, GqlError, PENDING, renderWithGraphQL } from '../apollo'
import { signInAs } from '../utils'

type Model = AdminModelsQuery['adminLlmModels'][number]

const model = (id: string, name: string, displayName: string, extra: Partial<Model> = {}): Model => ({
  id,
  providerId: 'prov-openai',
  provider: 'openai',
  name,
  displayName,
  contextWindow: 128000,
  maxOutputTokens: 16000,
  inputPricePerMillion: '2.500000',
  outputPricePerMillion: '10.000000',
  supportsVision: false,
  supportsTools: false,
  supportsTemperature: true,
  defaultTemperature: null,
  isDefault: false,
  settings: null,
  isActive: true,
  ...extra,
})

const providers: LlmProvidersQuery = {
  llmProviders: [
    {
      id: 'prov-openai',
      name: 'openai',
      displayName: 'OpenAI',
      isActive: true,
      configured: true,
      modelCount: 2,
      createdAt: '2026-01-01T00:00:00Z',
    },
    {
      id: 'prov-anthropic',
      name: 'anthropic',
      displayName: 'Anthropic',
      isActive: true,
      configured: true,
      modelCount: 0,
      createdAt: '2026-01-01T00:00:00Z',
    },
  ],
}

const models: AdminModelsQuery = {
  adminLlmModels: [
    model('m1', 'gpt-5', 'GPT-5', { isDefault: true, supportsVision: true, supportsTools: true }),
    model('m2', 'gpt-4o-mini', 'GPT-4o mini', { contextWindow: null, settings: { effort: 'low' } }),
    model('m3', 'gpt-3', 'GPT-3', { isActive: false }),
  ],
}

describe('admin LLM models page', () => {
  beforeEach(() => {
    toast.success.mockReset()
    toast.error.mockReset()
    signInAs({ role: 'super_admin', permissions: ['*'] })
  })

  it('shows a loading skeleton', () => {
    renderWithGraphQL(<ModelsPage />, {
      handlers: { LlmProviders: providers, AdminModels: () => PENDING },
    })
    expect(screen.getByRole('heading', { name: 'LLM models' })).toBeInTheDocument()
    expect(screen.getByLabelText('Loading')).toBeInTheDocument()
  })

  it('shows errors with a retry', async () => {
    let fail = true
    renderWithGraphQL(<ModelsPage />, {
      handlers: {
        LlmProviders: providers,
        AdminModels: () => (fail ? new GqlError('Models unavailable') : models),
      },
    })
    expect(await screen.findByRole('alert')).toHaveTextContent('Models unavailable')
    fail = false
    await userEvent.click(screen.getByRole('button', { name: 'Try again' }))
    expect(await screen.findByText('GPT-5')).toBeInTheDocument()
  })

  it('shows an empty state', async () => {
    renderWithGraphQL(<ModelsPage />, {
      handlers: { LlmProviders: providers, AdminModels: { adminLlmModels: [] } },
    })
    expect(await screen.findByText('Nothing here yet')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Add model/ })).toBeEnabled()
  })

  it('lists models with prices, capabilities and the default', async () => {
    const { calls } = renderWithGraphQL(<ModelsPage />, {
      handlers: { LlmProviders: providers, AdminModels: models },
    })
    expect(await screen.findByText('GPT-5')).toBeInTheDocument()
    expect(screen.getByLabelText('Default')).toBeInTheDocument()
    expect(screen.getByText('openai/gpt-5')).toBeInTheDocument()
    expect(screen.getAllByText('$2.5 / $10')).toHaveLength(3)
    expect(screen.getAllByText('128,000').length).toBeGreaterThan(0)
    expect(screen.getByText('Vision')).toBeInTheDocument()
    expect(screen.getByText('Tools')).toBeInTheDocument()
    expect(callsTo(calls, 'AdminModels')[0]).toEqual({ providerId: null, includeInactive: true })
  })

  it('hides disabled models on request', async () => {
    const { calls } = renderWithGraphQL(<ModelsPage />, {
      handlers: { LlmProviders: providers, AdminModels: models },
    })
    await screen.findByText('GPT-5')
    await userEvent.click(screen.getByRole('checkbox', { name: 'Show disabled' }))
    await waitFor(() =>
      expect(callsTo(calls, 'AdminModels').at(-1)).toEqual({
        providerId: null,
        includeInactive: false,
      }),
    )
  })

  it('derives the provider list from models for admins who cannot list providers', async () => {
    signInAs({ role: 'admin', permissions: ['llm:manage'] })
    const { calls } = renderWithGraphQL(<ModelsPage />, { handlers: { AdminModels: models } })
    await screen.findByText('GPT-5')
    expect(callsTo(calls, 'LlmProviders')).toHaveLength(0)
    await userEvent.click(screen.getByRole('button', { name: /Add model/ }))
    const dialog = await screen.findByRole('dialog', { name: 'Add model' })
    expect(within(dialog).getByRole('combobox', { name: 'Provider' })).toHaveTextContent('openai')
  })

  it('disables "Add model" until a provider exists', async () => {
    renderWithGraphQL(<ModelsPage />, {
      handlers: { LlmProviders: { llmProviders: [] }, AdminModels: { adminLlmModels: [] } },
    })
    await screen.findByText('Nothing here yet')
    expect(screen.getByRole('button', { name: /Add model/ })).toBeDisabled()
  })

  it('adds a model', async () => {
    const create = vi.fn(() => ({ createLlmModel: { id: 'm9' } }))
    renderWithGraphQL(<ModelsPage />, {
      handlers: { LlmProviders: providers, AdminModels: models, CreateModel: create },
    })
    await screen.findByText('GPT-5')
    await userEvent.click(screen.getByRole('button', { name: /Add model/ }))
    const dialog = await screen.findByRole('dialog', { name: 'Add model' })
    const save = within(dialog).getByRole('button', { name: 'Save' })
    expect(save).toBeDisabled()
    await userEvent.type(within(dialog).getByLabelText('Model id'), ' o5 ')
    await userEvent.type(within(dialog).getByLabelText('Display name'), 'O5')
    await userEvent.type(within(dialog).getByLabelText('Context window (tokens)'), '200000')
    await userEvent.type(within(dialog).getByLabelText('Max output tokens'), 'abc')
    const input = within(dialog).getByLabelText('Input price / 1M')
    await userEvent.clear(input)
    await userEvent.type(input, '1.5.0')
    expect(input).toHaveAttribute('aria-invalid', 'true')
    expect(save).toBeDisabled()
    await userEvent.clear(input)
    await userEvent.type(input, '1.25')
    await userEvent.click(within(dialog).getByRole('checkbox', { name: 'Vision' }))
    await userEvent.click(within(dialog).getByRole('checkbox', { name: 'Temperature' }))
    const settings = within(dialog).getByLabelText('Settings (JSON, optional)')
    await userEvent.type(settings, '[[]')
    expect(within(dialog).getByText('Must be a JSON object')).toBeInTheDocument()
    await userEvent.clear(settings)
    await userEvent.type(settings, '{{bad')
    expect(within(dialog).getByText('Invalid JSON')).toBeInTheDocument()
    expect(save).toBeDisabled()
    await userEvent.clear(settings)
    await userEvent.type(settings, '{{"effort": "low"}')
    expect(save).toBeEnabled()
    await userEvent.click(save)
    await waitFor(() => expect(toast.success).toHaveBeenCalledWith('Model added'))
    expect(create).toHaveBeenCalledWith({
      input: {
        displayName: 'O5',
        contextWindow: 200000,
        maxOutputTokens: null,
        inputPricePerMillion: '1.25',
        outputPricePerMillion: '0',
        supportsVision: true,
        supportsTools: false,
        supportsTemperature: false,
        settings: { effort: 'low' },
        providerId: 'prov-openai',
        name: 'o5',
        isActive: true,
      },
    })
  })

  it('edits a model with its current values', async () => {
    const update = vi.fn(() => ({ updateLlmModel: { id: 'm2', isActive: true } }))
    renderWithGraphQL(<ModelsPage />, {
      handlers: { LlmProviders: providers, AdminModels: models, UpdateModel: update },
    })
    await userEvent.click(await screen.findByRole('button', { name: 'Actions for GPT-4o mini' }))
    await userEvent.click(await screen.findByRole('menuitem', { name: 'Edit' }))
    const dialog = await screen.findByRole('dialog', { name: 'Edit GPT-4o mini' })
    expect(within(dialog).queryByLabelText('Model id')).not.toBeInTheDocument()
    expect(within(dialog).getByLabelText('Settings (JSON, optional)')).toHaveValue(
      JSON.stringify({ effort: 'low' }, null, 2),
    )
    const display = within(dialog).getByLabelText('Display name')
    await userEvent.clear(display)
    await userEvent.type(display, 'GPT-4o Mini')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Save' }))
    await waitFor(() => expect(toast.success).toHaveBeenCalledWith('Model updated'))
    expect(update).toHaveBeenCalledWith({
      id: 'm2',
      input: {
        displayName: 'GPT-4o Mini',
        contextWindow: null,
        maxOutputTokens: 16000,
        inputPricePerMillion: '2.500000',
        outputPricePerMillion: '10.000000',
        supportsVision: false,
        supportsTools: false,
        supportsTemperature: true,
        settings: { effort: 'low' },
      },
    })
  })

  it('protects the default model from being disabled or deleted', async () => {
    renderWithGraphQL(<ModelsPage />, {
      handlers: { LlmProviders: providers, AdminModels: models },
    })
    await userEvent.click(await screen.findByRole('button', { name: 'Actions for GPT-5' }))
    expect(await screen.findByRole('menuitem', { name: 'Edit' })).toBeInTheDocument()
    expect(screen.queryByRole('menuitem', { name: 'Make default' })).not.toBeInTheDocument()
    expect(screen.queryByRole('menuitem', { name: 'Disable' })).not.toBeInTheDocument()
    expect(screen.queryByRole('menuitem', { name: 'Delete' })).not.toBeInTheDocument()
  })

  it('makes a model the default, toggles it and deletes it', async () => {
    const setDefault = vi.fn(() => ({ setDefaultLlmModel: { id: 'm2', isDefault: true } }))
    const update = vi.fn(() => ({ updateLlmModel: { id: 'm3', isActive: true } }))
    const remove = vi.fn(() => ({ deleteLlmModel: { success: true } }))
    renderWithGraphQL(<ModelsPage />, {
      handlers: {
        LlmProviders: providers,
        AdminModels: models,
        SetDefaultModel: setDefault,
        UpdateModel: update,
        DeleteModel: remove,
      },
    })
    await userEvent.click(await screen.findByRole('button', { name: 'Actions for GPT-4o mini' }))
    await userEvent.click(await screen.findByRole('menuitem', { name: 'Make default' }))
    await waitFor(() => expect(toast.success).toHaveBeenCalledWith('Default model changed'))
    expect(setDefault).toHaveBeenCalledWith({ id: 'm2' })

    await userEvent.click(screen.getByRole('button', { name: 'Actions for GPT-4o mini' }))
    await userEvent.click(await screen.findByRole('menuitem', { name: 'Disable' }))
    await waitFor(() => expect(toast.success).toHaveBeenCalledWith('Model disabled'))
    expect(update).toHaveBeenLastCalledWith({ id: 'm2', input: { isActive: false } })

    await userEvent.click(screen.getByRole('button', { name: 'Actions for GPT-3' }))
    expect(screen.queryByRole('menuitem', { name: 'Make default' })).not.toBeInTheDocument()
    await userEvent.click(await screen.findByRole('menuitem', { name: 'Enable' }))
    await waitFor(() => expect(toast.success).toHaveBeenCalledWith('Model enabled'))
    expect(update).toHaveBeenLastCalledWith({ id: 'm3', input: { isActive: true } })

    await userEvent.click(screen.getByRole('button', { name: 'Actions for GPT-3' }))
    await userEvent.click(await screen.findByRole('menuitem', { name: 'Delete' }))
    const confirm = await screen.findByRole('alertdialog')
    expect(confirm).toHaveTextContent('Delete GPT-3?')
    await userEvent.click(within(confirm).getByRole('button', { name: 'Delete' }))
    await waitFor(() => expect(toast.success).toHaveBeenCalledWith('Model deleted'))
    expect(remove).toHaveBeenCalledWith({ id: 'm3' })
  })
})
