import { useMutation, useQuery } from '@apollo/client/react'
import { MoreHorizontal, Plus, Star } from 'lucide-react'
import { useMemo, useState } from 'react'

import { ConfirmDialog } from '@/components/common/ConfirmDialog'
import { DataTable, type TableColumn } from '@/components/common/DataTable'
import { PageHeader } from '@/components/common/PageHeader'
import { StatusBadge } from '@/components/common/StatusBadge'
import { Badge } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import { Checkbox } from '@/components/ui/Checkbox'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/DropdownMenu'
import { Input } from '@/components/ui/Input'
import { Label } from '@/components/ui/Label'
import { Field, FilterSelect, FormDialog } from '@/features/admin/components/AdminControls'
import { orNullInt, runAction } from '@/features/admin/utils/adminActions'
import type { AdminModelsQuery as AdminModels } from '@/graphql/generated/graphql'
import {
  CreateModelMutation,
  DeleteModelMutation,
  SetDefaultModelMutation,
  UpdateModelMutation,
} from '@/graphql/mutations/admin'
import { ModelsQuery } from '@/graphql/queries'
import { AdminModelsQuery, LlmProvidersQuery } from '@/graphql/queries/admin'
import { useIsSuperAdmin } from '@/hooks/usePermission'
import { formatNumber } from '@/utils/format'

type Model = AdminModels['adminLlmModels'][number]

const DECIMAL = /^\d{1,6}(\.\d{1,6})?$/

function ModelForm({
  model,
  providers,
  open,
  onOpenChange,
  trigger,
}: {
  model?: Model
  providers: { id: string; displayName: string }[]
  open?: boolean
  onOpenChange?: (o: boolean) => void
  trigger?: React.ReactNode
}) {
  const refetchQueries = [AdminModelsQuery, ModelsQuery, LlmProvidersQuery]
  const [create] = useMutation(CreateModelMutation, { refetchQueries })
  const [update] = useMutation(UpdateModelMutation, { refetchQueries })
  const [providerId, setProviderId] = useState(model?.providerId ?? providers[0]?.id ?? '')
  const [name, setName] = useState(model?.name ?? '')
  const [displayName, setDisplayName] = useState(model?.displayName ?? '')
  const [contextWindow, setContextWindow] = useState(model?.contextWindow?.toString() ?? '')
  const [maxOutput, setMaxOutput] = useState(model?.maxOutputTokens?.toString() ?? '')
  const [inputPrice, setInputPrice] = useState(model?.inputPricePerMillion ?? '0')
  const [outputPrice, setOutputPrice] = useState(model?.outputPricePerMillion ?? '0')
  const [vision, setVision] = useState(model?.supportsVision ?? false)
  const [tools, setTools] = useState(model?.supportsTools ?? false)
  const [temperature, setTemperature] = useState(model?.supportsTemperature ?? true)
  const [settings, setSettings] = useState(
    model?.settings ? JSON.stringify(model.settings, null, 2) : '',
  )

  let parsedSettings: unknown = null
  let settingsError: string | null = null
  if (settings.trim()) {
    try {
      parsedSettings = JSON.parse(settings)
      if (!parsedSettings || typeof parsedSettings !== 'object' || Array.isArray(parsedSettings))
        settingsError = 'Must be a JSON object'
    } catch {
      settingsError = 'Invalid JSON'
    }
  }
  const valid =
    displayName.trim() &&
    (model || (providerId && name.trim())) &&
    DECIMAL.test(inputPrice) &&
    DECIMAL.test(outputPrice) &&
    !settingsError

  const common = {
    displayName: displayName.trim(),
    contextWindow: orNullInt(contextWindow),
    maxOutputTokens: orNullInt(maxOutput),
    inputPricePerMillion: inputPrice,
    outputPricePerMillion: outputPrice,
    supportsVision: vision,
    supportsTools: tools,
    supportsTemperature: temperature,
    settings: parsedSettings,
  }

  return (
    <FormDialog
      open={open}
      onOpenChange={onOpenChange}
      trigger={trigger}
      title={model ? `Edit ${model.displayName}` : 'Add model'}
      description="Prices are USD per million tokens and drive usage cost limits. Settings are request options only; credentials are refused."
      submitDisabled={!valid}
      onSubmit={() =>
        model
          ? runAction(() => update({ variables: { id: model.id, input: common } }), 'Model updated')
          : runAction(
              () =>
                create({
                  variables: {
                    input: { ...common, providerId, name: name.trim(), isActive: true },
                  },
                }),
              'Model added',
            )
      }
    >
      {model ? null : (
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Provider">
            <FilterSelect
              label="Provider"
              value={providerId}
              onChange={setProviderId}
              options={providers.map((p) => ({ value: p.id, label: p.displayName }))}
              className="w-full"
            />
          </Field>
          <Field label="Model id" htmlFor="m-name" hint="The provider's id, e.g. gpt-5">
            <Input id="m-name" value={name} onChange={(e) => setName(e.target.value)} />
          </Field>
        </div>
      )}
      <Field label="Display name" htmlFor="m-display">
        <Input
          id="m-display"
          value={displayName}
          onChange={(e) => setDisplayName(e.target.value)}
          maxLength={100}
        />
      </Field>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Context window (tokens)" htmlFor="m-ctx">
          <Input
            id="m-ctx"
            inputMode="numeric"
            value={contextWindow}
            onChange={(e) => setContextWindow(e.target.value)}
          />
        </Field>
        <Field label="Max output tokens" htmlFor="m-out">
          <Input
            id="m-out"
            inputMode="numeric"
            value={maxOutput}
            onChange={(e) => setMaxOutput(e.target.value)}
          />
        </Field>
        <Field label="Input price / 1M" htmlFor="m-pin">
          <Input
            id="m-pin"
            inputMode="decimal"
            value={inputPrice}
            onChange={(e) => setInputPrice(e.target.value)}
            aria-invalid={!DECIMAL.test(inputPrice)}
          />
        </Field>
        <Field label="Output price / 1M" htmlFor="m-pout">
          <Input
            id="m-pout"
            inputMode="decimal"
            value={outputPrice}
            onChange={(e) => setOutputPrice(e.target.value)}
            aria-invalid={!DECIMAL.test(outputPrice)}
          />
        </Field>
      </div>
      <div className="flex flex-wrap gap-4">
        <Label className="font-normal">
          <Checkbox checked={vision} onCheckedChange={(v) => setVision(v === true)} /> Vision
        </Label>
        <Label className="font-normal">
          <Checkbox checked={tools} onCheckedChange={(v) => setTools(v === true)} /> Tools
        </Label>
        <Label className="font-normal">
          <Checkbox checked={temperature} onCheckedChange={(v) => setTemperature(v === true)} />{' '}
          Temperature
        </Label>
      </div>
      <Field
        label="Settings (JSON, optional)"
        htmlFor="m-settings"
        hint={settingsError ?? 'e.g. {"effort": "low"}'}
      >
        <textarea
          id="m-settings"
          value={settings}
          onChange={(e) => setSettings(e.target.value)}
          rows={3}
          className="w-full rounded-md border bg-transparent px-3 py-2 font-mono text-xs"
          aria-invalid={Boolean(settingsError)}
        />
      </Field>
    </FormDialog>
  )
}

function ModelActions({
  model,
  providers,
}: {
  model: Model
  providers: { id: string; displayName: string }[]
}) {
  const refetchQueries = [AdminModelsQuery, ModelsQuery, LlmProvidersQuery]
  const [update] = useMutation(UpdateModelMutation, { refetchQueries })
  const [setDefault] = useMutation(SetDefaultModelMutation, { refetchQueries })
  const [remove] = useMutation(DeleteModelMutation, { refetchQueries })
  const [editing, setEditing] = useState(false)
  const [deleting, setDeleting] = useState(false)
  return (
    <>
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <Button variant="ghost" size="icon" aria-label={`Actions for ${model.displayName}`}>
            <MoreHorizontal />
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end">
          <DropdownMenuItem onSelect={() => setEditing(true)}>Edit</DropdownMenuItem>
          {!model.isDefault && model.isActive ? (
            <DropdownMenuItem
              onSelect={() =>
                void runAction(
                  () => setDefault({ variables: { id: model.id } }),
                  'Default model changed',
                )
              }
            >
              Make default
            </DropdownMenuItem>
          ) : null}
          {!model.isDefault ? (
            <DropdownMenuItem
              onSelect={() =>
                void runAction(
                  () =>
                    update({ variables: { id: model.id, input: { isActive: !model.isActive } } }),
                  model.isActive ? 'Model disabled' : 'Model enabled',
                )
              }
            >
              {model.isActive ? 'Disable' : 'Enable'}
            </DropdownMenuItem>
          ) : null}
          {!model.isDefault ? (
            <>
              <DropdownMenuSeparator />
              <DropdownMenuItem variant="destructive" onSelect={() => setDeleting(true)}>
                Delete
              </DropdownMenuItem>
            </>
          ) : null}
        </DropdownMenuContent>
      </DropdownMenu>
      {editing ? (
        <ModelForm model={model} providers={providers} open={editing} onOpenChange={setEditing} />
      ) : null}
      <ConfirmDialog
        open={deleting}
        onOpenChange={setDeleting}
        title={`Delete ${model.displayName}?`}
        description="Only models never used can be deleted; disable used ones instead."
        confirmLabel="Delete"
        destructive
        onConfirm={() => runAction(() => remove({ variables: { id: model.id } }), 'Model deleted')}
      />
    </>
  )
}

export default function ModelsPage() {
  const [provider, setProvider] = useState('all')
  const [includeInactive, setIncludeInactive] = useState(true)
  const superAdmin = useIsSuperAdmin()
  // Provider names are only listable by Super Admins; others filter by the model's provider name.
  const providersQuery = useQuery(LlmProvidersQuery, { skip: !superAdmin })
  const { data, loading, error, refetch } = useQuery(AdminModelsQuery, {
    variables: { providerId: provider === 'all' ? null : provider, includeInactive },
  })
  const models = useMemo(() => data?.adminLlmModels ?? [], [data])
  const providers = useMemo(() => {
    if (providersQuery.data)
      return providersQuery.data.llmProviders.map((p) => ({ id: p.id, displayName: p.displayName }))
    const seen = new Map<string, string>()
    for (const m of models) seen.set(m.providerId, m.provider)
    return [...seen].map(([id, displayName]) => ({ id, displayName }))
  }, [models, providersQuery.data])

  const columns = useMemo<TableColumn<Model>[]>(
    () => [
      {
        id: 'model',
        header: 'Model',
        accessorFn: (m) => m.displayName,
        cell: ({ row }) => (
          <div>
            <p className="flex items-center gap-1 font-medium">
              {row.original.displayName}
              {row.original.isDefault ? (
                <Star className="size-3.5 fill-current" aria-label="Default" />
              ) : null}
            </p>
            <code className="text-xs text-muted-foreground">
              {row.original.provider}/{row.original.name}
            </code>
          </div>
        ),
      },
      {
        id: 'context',
        header: 'Context',
        accessorFn: (m) => m.contextWindow ?? 0,
        cell: ({ row }) => formatNumber(row.original.contextWindow),
      },
      {
        id: 'max',
        header: 'Max output',
        accessorFn: (m) => m.maxOutputTokens ?? 0,
        cell: ({ row }) => formatNumber(row.original.maxOutputTokens),
      },
      {
        id: 'price',
        header: 'Price / 1M (in / out)',
        accessorFn: (m) => Number(m.inputPricePerMillion),
        cell: ({ row }) =>
          `$${Number(row.original.inputPricePerMillion)} / $${Number(row.original.outputPricePerMillion)}`,
      },
      {
        id: 'caps',
        header: 'Capabilities',
        enableSorting: false,
        cell: ({ row }) => (
          <div className="flex flex-wrap gap-1">
            {row.original.supportsVision ? <Badge variant="outline">Vision</Badge> : null}
            {row.original.supportsTools ? <Badge variant="outline">Tools</Badge> : null}
          </div>
        ),
      },
      {
        id: 'status',
        header: 'Status',
        accessorFn: (m) => (m.isActive ? 1 : 0),
        cell: ({ row }) => <StatusBadge status={row.original.isActive ? 'ACTIVE' : 'CANCELLED'} />,
      },
      {
        id: 'actions',
        header: '',
        enableSorting: false,
        cell: ({ row }) => <ModelActions model={row.original} providers={providers} />,
      },
    ],
    [providers],
  )

  return (
    <div>
      <PageHeader
        title="LLM models"
        actions={
          <ModelForm
            providers={providers}
            trigger={
              <Button disabled={!providers.length}>
                <Plus /> Add model
              </Button>
            }
          />
        }
      />
      <DataTable
        columns={columns}
        data={models}
        loading={loading}
        error={error}
        onRetry={() => void refetch()}
        getRowId={(m) => m.id}
        toolbar={
          <>
            <FilterSelect
              label="Provider"
              value={provider}
              onChange={setProvider}
              options={[
                { value: 'all', label: 'All providers' },
                ...providers.map((p) => ({ value: p.id, label: p.displayName })),
              ]}
            />
            <Label className="font-normal">
              <Checkbox
                checked={includeInactive}
                onCheckedChange={(v) => setIncludeInactive(v === true)}
              />{' '}
              Show disabled
            </Label>
          </>
        }
      />
    </div>
  )
}
