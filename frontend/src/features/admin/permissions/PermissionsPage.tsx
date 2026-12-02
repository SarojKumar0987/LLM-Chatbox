import { useMutation, useQuery } from '@apollo/client/react'
import { Plus, Trash2 } from 'lucide-react'
import { useMemo, useState } from 'react'

import { ConfirmDialog } from '@/components/common/ConfirmDialog'
import { DataTable, type TableColumn } from '@/components/common/DataTable'
import { PageHeader } from '@/components/common/PageHeader'
import { Badge } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import { Input } from '@/components/ui/Input'
import { Field, FormDialog } from '@/features/admin/components/AdminControls'
import { orNull, runAction } from '@/features/admin/utils/adminActions'
import type { AdminPermissionsQuery } from '@/graphql/generated/graphql'
import { CreatePermissionMutation, DeletePermissionMutation } from '@/graphql/mutations/admin'
import { PermissionsQuery } from '@/graphql/queries/admin'
import { useDebounce } from '@/hooks/useDebounce'
import { useIsSuperAdmin } from '@/hooks/usePermission'

type Permission = AdminPermissionsQuery['permissions']['items'][number]

export default function PermissionsPage() {
  const superAdmin = useIsSuperAdmin()
  const [search, setSearch] = useState('')
  const q = useDebounce(search.trim())
  const { data, loading, error, refetch } = useQuery(PermissionsQuery, {
    variables: { search: q || null, offset: 0, limit: 100 },
  })
  const [create] = useMutation(CreatePermissionMutation, { refetchQueries: [PermissionsQuery] })
  const [remove] = useMutation(DeletePermissionMutation, { refetchQueries: [PermissionsQuery] })
  const [name, setName] = useState('')
  const [description, setDescription] = useState('')

  const columns = useMemo<TableColumn<Permission>[]>(
    () => [
      {
        id: 'name',
        header: 'Name',
        accessorFn: (p) => p.name,
        cell: ({ row }) => <code className="text-sm">{row.original.name}</code>,
      },
      { id: 'description', header: 'Description', accessorFn: (p) => p.description ?? '' },
      {
        id: 'kind',
        header: 'Type',
        accessorFn: (p) => (p.isBuiltIn ? 0 : 1),
        cell: ({ row }) =>
          row.original.isBuiltIn ? (
            <Badge variant="secondary">Built-in</Badge>
          ) : (
            <Badge variant="outline">Custom</Badge>
          ),
      },
      {
        id: 'actions',
        header: '',
        enableSorting: false,
        cell: ({ row }) =>
          superAdmin && !row.original.isBuiltIn ? (
            <ConfirmDialog
              trigger={
                <Button variant="ghost" size="icon" aria-label={`Delete ${row.original.name}`}>
                  <Trash2 />
                </Button>
              }
              title={`Delete ${row.original.name}?`}
              description="It is removed from every role."
              confirmLabel="Delete"
              destructive
              onConfirm={() =>
                runAction(
                  () => remove({ variables: { id: row.original.id } }),
                  'Permission deleted',
                )
              }
            />
          ) : null,
      },
    ],
    [remove, superAdmin],
  )

  return (
    <div>
      <PageHeader
        title="Permissions"
        description="Built-in permissions are used by the API and can’t be renamed or deleted."
        actions={
          superAdmin ? (
            <FormDialog
              trigger={
                <Button>
                  <Plus /> New permission
                </Button>
              }
              title="New permission"
              submitDisabled={!/^[a-z][a-z0-9_]*:[a-z][a-z0-9_]*$/.test(name)}
              onSubmit={async () => {
                const ok = await runAction(
                  () =>
                    create({ variables: { input: { name, description: orNull(description) } } }),
                  'Permission created',
                )
                if (ok) {
                  setName('')
                  setDescription('')
                }
                return ok
              }}
            >
              <Field label="Name" htmlFor="p-name" hint="resource:action, e.g. reports:export">
                <Input
                  id="p-name"
                  value={name}
                  onChange={(e) => setName(e.target.value.toLowerCase())}
                />
              </Field>
              <Field label="Description" htmlFor="p-desc">
                <Input
                  id="p-desc"
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                />
              </Field>
            </FormDialog>
          ) : null
        }
      />
      <DataTable
        columns={columns}
        data={data?.permissions.items ?? []}
        loading={loading}
        error={error}
        onRetry={() => void refetch()}
        getRowId={(p) => p.id}
        search={{ value: search, onChange: setSearch, placeholder: 'Search permissions' }}
      />
    </div>
  )
}
