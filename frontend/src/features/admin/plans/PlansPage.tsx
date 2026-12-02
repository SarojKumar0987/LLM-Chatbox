import { useMutation, useQuery } from '@apollo/client/react'
import { MoreHorizontal, Plus } from 'lucide-react'
import { useMemo, useState } from 'react'

import { ConfirmDialog } from '@/components/common/ConfirmDialog'
import { DataTable, type TableColumn } from '@/components/common/DataTable'
import { PageHeader } from '@/components/common/PageHeader'
import { StatusBadge } from '@/components/common/StatusBadge'
import { Button } from '@/components/ui/Button'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/DropdownMenu'
import { Input } from '@/components/ui/Input'
import { Field, FilterSelect, FormDialog } from '@/features/admin/components/AdminControls'
import { orNull, orNullInt, runAction } from '@/features/admin/utils/adminActions'
import type { BillingInterval, PlanFieldsFragment } from '@/graphql/generated/graphql'
import {
  CreatePlanMutation,
  DeactivatePlanMutation,
  DeletePlanMutation,
  SetPlanActiveMutation,
  UpdatePlanMutation,
} from '@/graphql/mutations/admin'
import { PlansQuery } from '@/graphql/queries'
import { AdminPlansQuery } from '@/graphql/queries/admin'
import { formatMoney, limitText } from '@/utils/format'

const PRICE = /^\d{1,8}(\.\d{1,2})?$/

function PlanForm({
  plan,
  open,
  onOpenChange,
  trigger,
}: {
  plan?: PlanFieldsFragment
  open?: boolean
  onOpenChange?: (o: boolean) => void
  trigger?: React.ReactNode
}) {
  const refetchQueries = [AdminPlansQuery, PlansQuery]
  const [create] = useMutation(CreatePlanMutation, { refetchQueries })
  const [update] = useMutation(UpdatePlanMutation, { refetchQueries })
  const [code, setCode] = useState(plan?.code ?? '')
  const [name, setName] = useState(plan?.name ?? '')
  const [description, setDescription] = useState(plan?.description ?? '')
  const [price, setPrice] = useState(plan?.price ?? '0')
  const [interval, setInterval] = useState<BillingInterval>(plan?.billingInterval ?? 'MONTH')
  const [dailyMessages, setDailyMessages] = useState(plan?.dailyMessageLimit?.toString() ?? '')
  const [dailyTokens, setDailyTokens] = useState(plan?.dailyTokenLimit?.toString() ?? '')
  const [monthlyTokens, setMonthlyTokens] = useState(plan?.monthlyTokenLimit?.toString() ?? '')
  const [sortOrder, setSortOrder] = useState(plan?.sortOrder.toString() ?? '0')
  const [features, setFeatures] = useState(JSON.stringify(plan?.features ?? {}, null, 2))
  const [providers, setProviders] = useState((plan?.providers ?? []).join(', '))

  let parsed: unknown = {}
  let featuresError: string | null = null
  try {
    parsed = JSON.parse(features || '{}')
    if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed))
      featuresError = 'Must be a JSON object'
  } catch {
    featuresError = 'Invalid JSON'
  }
  const valid =
    name.trim() && PRICE.test(price) && !featuresError && (plan || /^[a-z0-9_-]{2,50}$/.test(code))
  const providerNames = providers
    .split(',')
    .map((p) => p.trim())
    .filter(Boolean)

  const fields = {
    name: name.trim(),
    description: orNull(description),
    price,
    billingInterval: interval,
    dailyMessageLimit: orNullInt(dailyMessages),
    dailyTokenLimit: orNullInt(dailyTokens),
    monthlyTokenLimit: orNullInt(monthlyTokens),
    sortOrder: orNullInt(sortOrder) ?? 0,
    features: parsed,
    providerNames,
  }

  return (
    <FormDialog
      open={open}
      onOpenChange={onOpenChange}
      trigger={trigger}
      title={plan ? `Edit ${plan.name}` : 'New plan'}
      description="Prices include GST. Existing subscribers keep the price they paid; limits apply from their next request."
      submitDisabled={!valid}
      onSubmit={() =>
        plan
          ? runAction(() => update({ variables: { id: plan.id, input: fields } }), 'Plan updated')
          : runAction(
              () =>
                create({
                  variables: {
                    input: { ...fields, code, currency: 'INR', modelIds: [], isActive: true },
                  },
                }),
              'Plan created',
            )
      }
    >
      <div className="grid gap-4 sm:grid-cols-2">
        {plan ? null : (
          <Field label="Code" htmlFor="pl-code" hint="Unique, e.g. pro_monthly">
            <Input
              id="pl-code"
              value={code}
              onChange={(e) => setCode(e.target.value.toLowerCase())}
            />
          </Field>
        )}
        <Field label="Name" htmlFor="pl-name">
          <Input id="pl-name" value={name} onChange={(e) => setName(e.target.value)} />
        </Field>
        <Field label="Price (INR, GST incl.)" htmlFor="pl-price">
          <Input
            id="pl-price"
            inputMode="decimal"
            value={price}
            onChange={(e) => setPrice(e.target.value)}
            aria-invalid={!PRICE.test(price)}
          />
        </Field>
        <Field label="Billing">
          <FilterSelect
            label="Billing interval"
            value={interval}
            onChange={setInterval}
            options={[
              { value: 'MONTH', label: 'Monthly' },
              { value: 'YEAR', label: 'Yearly' },
            ]}
            className="w-full"
          />
        </Field>
        <Field label="Messages / day" htmlFor="pl-dm" hint="Empty = unlimited">
          <Input
            id="pl-dm"
            inputMode="numeric"
            value={dailyMessages}
            onChange={(e) => setDailyMessages(e.target.value)}
          />
        </Field>
        <Field label="Tokens / day" htmlFor="pl-dt">
          <Input
            id="pl-dt"
            inputMode="numeric"
            value={dailyTokens}
            onChange={(e) => setDailyTokens(e.target.value)}
          />
        </Field>
        <Field label="Tokens / month" htmlFor="pl-mt">
          <Input
            id="pl-mt"
            inputMode="numeric"
            value={monthlyTokens}
            onChange={(e) => setMonthlyTokens(e.target.value)}
          />
        </Field>
        <Field label="Sort order" htmlFor="pl-sort">
          <Input
            id="pl-sort"
            inputMode="numeric"
            value={sortOrder}
            onChange={(e) => setSortOrder(e.target.value)}
          />
        </Field>
      </div>
      <Field label="Description" htmlFor="pl-desc">
        <Input id="pl-desc" value={description} onChange={(e) => setDescription(e.target.value)} />
      </Field>
      <Field
        label="Providers (all their models)"
        htmlFor="pl-prov"
        hint="Comma-separated, e.g. anthropic, openai"
      >
        <Input id="pl-prov" value={providers} onChange={(e) => setProviders(e.target.value)} />
      </Field>
      <Field
        label="Features (JSON)"
        htmlFor="pl-feat"
        hint={featuresError ?? 'e.g. {"rag": "true", "max_file_size_mb": "20"}'}
      >
        <textarea
          id="pl-feat"
          rows={4}
          value={features}
          onChange={(e) => setFeatures(e.target.value)}
          className="w-full rounded-md border bg-transparent px-3 py-2 font-mono text-xs"
          aria-invalid={Boolean(featuresError)}
        />
      </Field>
    </FormDialog>
  )
}

function PlanActions({ plan }: { plan: PlanFieldsFragment }) {
  const refetchQueries = [AdminPlansQuery, PlansQuery]
  const [activate] = useMutation(SetPlanActiveMutation, { refetchQueries })
  const [deactivate] = useMutation(DeactivatePlanMutation, { refetchQueries })
  const [remove] = useMutation(DeletePlanMutation, { refetchQueries })
  const [editing, setEditing] = useState(false)
  const [deleting, setDeleting] = useState(false)
  return (
    <>
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <Button variant="ghost" size="icon" aria-label={`Actions for ${plan.name}`}>
            <MoreHorizontal />
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end">
          <DropdownMenuItem onSelect={() => setEditing(true)}>Edit</DropdownMenuItem>
          <DropdownMenuItem
            onSelect={() =>
              void runAction(
                () => (plan.isActive ? deactivate : activate)({ variables: { id: plan.id } }),
                plan.isActive ? 'Plan deactivated' : 'Plan activated',
              )
            }
          >
            {plan.isActive ? 'Deactivate' : 'Activate'}
          </DropdownMenuItem>
          <DropdownMenuSeparator />
          <DropdownMenuItem variant="destructive" onSelect={() => setDeleting(true)}>
            Delete
          </DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
      {editing ? <PlanForm plan={plan} open={editing} onOpenChange={setEditing} /> : null}
      <ConfirmDialog
        open={deleting}
        onOpenChange={setDeleting}
        title={`Delete ${plan.name}?`}
        description="Only plans nobody ever subscribed to can be deleted; deactivate the others to keep their history."
        confirmLabel="Delete"
        destructive
        onConfirm={() => runAction(() => remove({ variables: { id: plan.id } }), 'Plan deleted')}
      />
    </>
  )
}

const columns: TableColumn<PlanFieldsFragment>[] = [
  {
    id: 'plan',
    header: 'Plan',
    accessorFn: (p) => p.sortOrder,
    cell: ({ row }) => (
      <div>
        <p className="font-medium">{row.original.name}</p>
        <code className="text-xs text-muted-foreground">{row.original.code}</code>
      </div>
    ),
  },
  {
    id: 'price',
    header: 'Price',
    accessorFn: (p) => Number(p.price),
    cell: ({ row }) =>
      `${formatMoney(row.original.price, row.original.currency)} / ${row.original.billingInterval === 'YEAR' ? 'year' : 'month'}`,
  },
  {
    id: 'messages',
    header: 'Messages / day',
    accessorFn: (p) => p.dailyMessageLimit ?? Infinity,
    cell: ({ row }) => limitText(row.original.dailyMessageLimit),
  },
  {
    id: 'tokens',
    header: 'Tokens / month',
    accessorFn: (p) => p.monthlyTokenLimit ?? Infinity,
    cell: ({ row }) => limitText(row.original.monthlyTokenLimit),
  },
  {
    id: 'providers',
    header: 'Providers',
    enableSorting: false,
    cell: ({ row }) => row.original.providers.join(', ') || '—',
  },
  {
    id: 'status',
    header: 'Status',
    accessorFn: (p) => (p.isActive ? 1 : 0),
    cell: ({ row }) => <StatusBadge status={row.original.isActive ? 'ACTIVE' : 'CANCELLED'} />,
  },
  {
    id: 'actions',
    header: '',
    enableSorting: false,
    cell: ({ row }) => <PlanActions plan={row.original} />,
  },
]

export default function PlansPage() {
  const { data, loading, error, refetch } = useQuery(AdminPlansQuery)
  const plans = useMemo(
    () => [...(data?.adminPlans ?? [])].sort((a, b) => a.sortOrder - b.sortOrder),
    [data],
  )
  return (
    <div>
      <PageHeader
        title="Subscription plans"
        actions={
          <PlanForm
            trigger={
              <Button>
                <Plus /> New plan
              </Button>
            }
          />
        }
      />
      <DataTable
        columns={columns}
        data={plans}
        loading={loading}
        error={error}
        onRetry={() => void refetch()}
        getRowId={(p) => p.id}
      />
    </div>
  )
}
