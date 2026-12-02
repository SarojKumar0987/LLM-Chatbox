import { useMutation, useQuery } from '@apollo/client/react'
import { Plus, Trash2 } from 'lucide-react'
import { useMemo, useState } from 'react'

import { ConfirmDialog } from '@/components/common/ConfirmDialog'
import { DataTable, type TableColumn } from '@/components/common/DataTable'
import { PageHeader } from '@/components/common/PageHeader'
import { StatusBadge } from '@/components/common/StatusBadge'
import { Button } from '@/components/ui/Button'
import { Input } from '@/components/ui/Input'
import { Switch } from '@/components/ui/Switch'
import { Field, FormDialog } from '@/features/admin/components/AdminControls'
import { runAction } from '@/features/admin/utils/adminActions'
import type { LlmProvidersQuery } from '@/graphql/generated/graphql'
import {
  CreateProviderMutation,
  DeleteProviderMutation,
  UpdateProviderMutation,
} from '@/graphql/mutations/admin'
import { LlmProvidersQuery as ProvidersQuery } from '@/graphql/queries/admin'

type Provider = LlmProvidersQuery['llmProviders'][number]

/** Super Admin only. API keys are never shown or sent: they live in the server's
 * environment, and `configured` says whether one is set. */
export default function ProvidersPage() {
  const { data, loading, error, refetch } = useQuery(ProvidersQuery)
  const refetchQueries = [ProvidersQuery]
  const [create] = useMutation(CreateProviderMutation, { refetchQueries })
  const [update] = useMutation(UpdateProviderMutation, { refetchQueries })
  const [remove] = useMutation(DeleteProviderMutation, { refetchQueries })
  const [name, setName] = useState('')
  const [displayName, setDisplayName] = useState('')

  const columns = useMemo<TableColumn<Provider>[]>(
    () => [
      {
        id: 'name',
        header: 'Provider',
        accessorFn: (p) => p.displayName,
        cell: ({ row }) => (
          <div>
            <p className="font-medium">{row.original.displayName}</p>
            <code className="text-xs text-muted-foreground">{row.original.name}</code>
          </div>
        ),
      },
      {
        id: 'key',
        header: 'API key',
        accessorFn: (p) => (p.configured ? 1 : 0),
        cell: ({ row }) => (
          <StatusBadge
            status={row.original.configured ? 'ACTIVE' : 'PENDING'}
            className="capitalize"
          />
        ),
      },
      { id: 'models', header: 'Models', accessorFn: (p) => p.modelCount },
      {
        id: 'active',
        header: 'Enabled',
        accessorFn: (p) => (p.isActive ? 1 : 0),
        cell: ({ row }) => (
          <Switch
            checked={row.original.isActive}
            aria-label={`Enable ${row.original.displayName}`}
            onCheckedChange={(isActive) =>
              void runAction(
                () => update({ variables: { id: row.original.id, input: { isActive } } }),
                isActive ? 'Provider enabled' : 'Provider disabled',
              )
            }
          />
        ),
      },
      {
        id: 'actions',
        header: '',
        enableSorting: false,
        cell: ({ row }) =>
          row.original.modelCount === 0 ? (
            <ConfirmDialog
              trigger={
                <Button
                  variant="ghost"
                  size="icon"
                  aria-label={`Delete ${row.original.displayName}`}
                >
                  <Trash2 />
                </Button>
              }
              title={`Delete ${row.original.displayName}?`}
              confirmLabel="Delete"
              destructive
              onConfirm={() =>
                runAction(() => remove({ variables: { id: row.original.id } }), 'Provider deleted')
              }
            />
          ) : null,
      },
    ],
    [remove, update],
  )

  return (
    <div>
      <PageHeader
        title="LLM providers"
        description="API keys are configured on the server (environment variables) and are never shown here."
        actions={
          <FormDialog
            trigger={
              <Button>
                <Plus /> Add provider
              </Button>
            }
            title="Add provider"
            description="The server needs a matching client and API key before its models can answer."
            submitDisabled={!/^[a-z][a-z0-9_-]{1,49}$/.test(name) || !displayName.trim()}
            onSubmit={() =>
              runAction(
                () =>
                  create({
                    variables: { input: { name, displayName: displayName.trim(), isActive: true } },
                  }),
                'Provider added',
              )
            }
          >
            <Field label="Identifier" htmlFor="pr-name" hint="e.g. openai, anthropic, gemini">
              <Input
                id="pr-name"
                value={name}
                onChange={(e) => setName(e.target.value.toLowerCase())}
              />
            </Field>
            <Field label="Display name" htmlFor="pr-display">
              <Input
                id="pr-display"
                value={displayName}
                onChange={(e) => setDisplayName(e.target.value)}
                maxLength={100}
              />
            </Field>
          </FormDialog>
        }
      />
      <DataTable
        columns={columns}
        data={data?.llmProviders ?? []}
        loading={loading}
        error={error}
        onRetry={() => void refetch()}
        getRowId={(p) => p.id}
      />
    </div>
  )
}
