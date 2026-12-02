import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'

const toast = vi.hoisted(() =>
  Object.assign(vi.fn(), { success: vi.fn(), error: vi.fn(), info: vi.fn(), message: vi.fn() }),
)
vi.mock('sonner', () => ({ toast, Toaster: () => null }))

import PlansPage from '@/features/admin/plans/PlansPage'
import type { AdminPlansQuery } from '@/graphql/generated/graphql'

import { GqlError, PENDING, renderWithGraphQL } from '../apollo'
import { signInAs } from '../utils'

type Plan = AdminPlansQuery['adminPlans'][number]

const plan = (id: string, code: string, name: string, extra: Partial<Plan> = {}): Plan => ({
  id,
  code,
  name,
  description: null,
  price: '0.00',
  currency: 'INR',
  billingInterval: 'MONTH',
  validity: '1 month',
  dailyMessageLimit: null,
  dailyTokenLimit: null,
  monthlyTokenLimit: null,
  monthlyCostLimit: null,
  features: {},
  modelIds: [],
  providers: [],
  isActive: true,
  sortOrder: 0,
  ...extra,
})

const plans: AdminPlansQuery = {
  adminPlans: [
    plan('pl2', 'pro_yearly', 'Pro Yearly', {
      price: '4999.00',
      billingInterval: 'YEAR',
      sortOrder: 2,
      isActive: false,
      providers: ['anthropic', 'openai'],
    }),
    plan('pl1', 'free', 'Free', { dailyMessageLimit: 20, monthlyTokenLimit: 100000, sortOrder: 1 }),
  ],
}

describe('admin plans page', () => {
  beforeEach(() => {
    toast.success.mockReset()
    toast.error.mockReset()
    signInAs({ role: 'admin', permissions: ['plans:manage'] })
  })

  it('shows a loading skeleton', () => {
    renderWithGraphQL(<PlansPage />, { handlers: { AdminPlans: () => PENDING } })
    expect(screen.getByRole('heading', { name: 'Subscription plans' })).toBeInTheDocument()
    expect(screen.getByLabelText('Loading')).toBeInTheDocument()
  })

  it('shows errors with a retry', async () => {
    let fail = true
    renderWithGraphQL(<PlansPage />, {
      handlers: { AdminPlans: () => (fail ? new GqlError('Plans unavailable') : plans) },
    })
    expect(await screen.findByRole('alert')).toHaveTextContent('Plans unavailable')
    fail = false
    await userEvent.click(screen.getByRole('button', { name: 'Try again' }))
    expect(await screen.findByText('Pro Yearly')).toBeInTheDocument()
  })

  it('shows an empty state', async () => {
    renderWithGraphQL(<PlansPage />, { handlers: { AdminPlans: { adminPlans: [] } } })
    expect(await screen.findByText('Nothing here yet')).toBeInTheDocument()
  })

  it('lists plans in sort order with prices, limits and status', async () => {
    renderWithGraphQL(<PlansPage />, { handlers: { AdminPlans: plans } })
    expect(await screen.findByText('Pro Yearly')).toBeInTheDocument()
    const rows = screen.getAllByRole('row').slice(1)
    expect(rows[0]).toHaveTextContent('Free')
    expect(rows[0]).toHaveTextContent('/ month')
    expect(rows[0]).toHaveTextContent('20')
    expect(rows[0]).toHaveTextContent('100,000')
    expect(rows[0]).toHaveTextContent('Active')
    expect(rows[1]).toHaveTextContent('Pro Yearly')
    expect(rows[1]).toHaveTextContent('4,999')
    expect(rows[1]).toHaveTextContent('/ year')
    expect(rows[1]).toHaveTextContent('Unlimited')
    expect(rows[1]).toHaveTextContent('anthropic, openai')
  })

  it('creates a plan', async () => {
    const create = vi.fn(() => ({ createPlan: { id: 'pl9' } }))
    renderWithGraphQL(<PlansPage />, { handlers: { AdminPlans: plans, CreatePlan: create } })
    await screen.findByText('Free')
    await userEvent.click(screen.getByRole('button', { name: /New plan/ }))
    const dialog = await screen.findByRole('dialog', { name: 'New plan' })
    const save = within(dialog).getByRole('button', { name: 'Save' })
    expect(save).toBeDisabled()
    await userEvent.type(within(dialog).getByLabelText('Code'), 'Team_Monthly')
    await userEvent.type(within(dialog).getByLabelText('Name'), ' Team ')
    const price = within(dialog).getByLabelText('Price (INR, GST incl.)')
    await userEvent.clear(price)
    await userEvent.type(price, '99.999')
    expect(save).toBeDisabled()
    await userEvent.clear(price)
    await userEvent.type(price, '999.00')
    await userEvent.type(within(dialog).getByLabelText('Messages / day'), '200')
    await userEvent.type(within(dialog).getByLabelText('Tokens / month'), '5000000')
    const sort = within(dialog).getByLabelText('Sort order')
    await userEvent.clear(sort)
    await userEvent.type(sort, '3')
    await userEvent.type(within(dialog).getByLabelText('Description'), 'For teams')
    await userEvent.type(
      within(dialog).getByLabelText('Providers (all their models)'),
      'anthropic, , openai',
    )
    const features = within(dialog).getByLabelText('Features (JSON)')
    await userEvent.clear(features)
    await userEvent.type(features, '[[1]')
    expect(within(dialog).getByText('Must be a JSON object')).toBeInTheDocument()
    expect(save).toBeDisabled()
    await userEvent.clear(features)
    await userEvent.type(features, '{{"rag": "true"}')
    expect(save).toBeEnabled()
    await userEvent.click(save)
    await waitFor(() => expect(toast.success).toHaveBeenCalledWith('Plan created'))
    expect(create).toHaveBeenCalledWith({
      input: {
        name: 'Team',
        description: 'For teams',
        price: '999.00',
        billingInterval: 'MONTH',
        dailyMessageLimit: 200,
        dailyTokenLimit: null,
        monthlyTokenLimit: 5000000,
        sortOrder: 3,
        features: { rag: 'true' },
        providerNames: ['anthropic', 'openai'],
        code: 'team_monthly',
        currency: 'INR',
        modelIds: [],
        isActive: true,
      },
    })
  })

  it('flags invalid feature JSON', async () => {
    renderWithGraphQL(<PlansPage />, { handlers: { AdminPlans: plans } })
    await screen.findByText('Free')
    await userEvent.click(screen.getByRole('button', { name: /New plan/ }))
    const dialog = await screen.findByRole('dialog')
    const features = within(dialog).getByLabelText('Features (JSON)')
    await userEvent.clear(features)
    await userEvent.type(features, '{{oops')
    expect(within(dialog).getByText('Invalid JSON')).toBeInTheDocument()
  })

  it('edits a plan with its current values', async () => {
    const update = vi.fn(() => ({ updatePlan: { id: 'pl1' } }))
    renderWithGraphQL(<PlansPage />, { handlers: { AdminPlans: plans, UpdatePlan: update } })
    await userEvent.click(await screen.findByRole('button', { name: 'Actions for Free' }))
    await userEvent.click(await screen.findByRole('menuitem', { name: 'Edit' }))
    const dialog = await screen.findByRole('dialog', { name: 'Edit Free' })
    expect(within(dialog).queryByLabelText('Code')).not.toBeInTheDocument()
    expect(within(dialog).getByLabelText('Messages / day')).toHaveValue('20')
    const messages = within(dialog).getByLabelText('Messages / day')
    await userEvent.clear(messages)
    await userEvent.type(messages, '50')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Save' }))
    await waitFor(() => expect(toast.success).toHaveBeenCalledWith('Plan updated'))
    expect(update).toHaveBeenCalledWith({
      id: 'pl1',
      input: {
        name: 'Free',
        description: null,
        price: '0.00',
        billingInterval: 'MONTH',
        dailyMessageLimit: 50,
        dailyTokenLimit: null,
        monthlyTokenLimit: 100000,
        sortOrder: 1,
        features: {},
        providerNames: [],
      },
    })
  })

  it('activates, deactivates and deletes plans', async () => {
    const activate = vi.fn(() => ({ activatePlan: { id: 'pl2', isActive: true } }))
    const deactivate = vi.fn(() => ({ deactivatePlan: { id: 'pl1', isActive: false } }))
    const remove = vi.fn(() => ({ deletePlan: { success: true } }))
    renderWithGraphQL(<PlansPage />, {
      handlers: {
        AdminPlans: plans,
        ActivatePlan: activate,
        DeactivatePlan: deactivate,
        DeletePlan: remove,
      },
    })
    await userEvent.click(await screen.findByRole('button', { name: 'Actions for Pro Yearly' }))
    await userEvent.click(await screen.findByRole('menuitem', { name: 'Activate' }))
    await waitFor(() => expect(toast.success).toHaveBeenCalledWith('Plan activated'))
    expect(activate).toHaveBeenCalledWith({ id: 'pl2' })

    await userEvent.click(screen.getByRole('button', { name: 'Actions for Free' }))
    await userEvent.click(await screen.findByRole('menuitem', { name: 'Deactivate' }))
    await waitFor(() => expect(toast.success).toHaveBeenCalledWith('Plan deactivated'))
    expect(deactivate).toHaveBeenCalledWith({ id: 'pl1' })

    await userEvent.click(screen.getByRole('button', { name: 'Actions for Free' }))
    await userEvent.click(await screen.findByRole('menuitem', { name: 'Delete' }))
    const confirm = await screen.findByRole('alertdialog')
    expect(confirm).toHaveTextContent('Delete Free?')
    await userEvent.click(within(confirm).getByRole('button', { name: 'Delete' }))
    await waitFor(() => expect(toast.success).toHaveBeenCalledWith('Plan deleted'))
    expect(remove).toHaveBeenCalledWith({ id: 'pl1' })
  })
})
