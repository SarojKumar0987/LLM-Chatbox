import { useMutation, useQuery } from '@apollo/client/react'
import { Plus, Trash2 } from 'lucide-react'
import { useState } from 'react'

import { ConfirmDialog } from '@/components/common/ConfirmDialog'
import { EmptyState, ErrorState } from '@/components/common/EmptyState'
import { ListSkeleton } from '@/components/common/Loader'
import { PageHeader } from '@/components/common/PageHeader'
import { Badge } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/Card'
import { Checkbox } from '@/components/ui/Checkbox'
import { Input } from '@/components/ui/Input'
import { Label } from '@/components/ui/Label'
import { Field, FormDialog } from '@/features/admin/components/AdminControls'
import { orNull, runAction } from '@/features/admin/utils/adminActions'
import type { RolesQuery as RolesResult } from '@/graphql/generated/graphql'
import {
  AssignPermissionMutation,
  CreateRoleMutation,
  DeleteRoleMutation,
} from '@/graphql/mutations/admin'
import { PermissionsQuery, RolesQuery } from '@/graphql/queries/admin'
import { useIsSuperAdmin } from '@/hooks/usePermission'
import { humanize } from '@/utils/format'

type Role = RolesResult['roles'][number]

const BUILT_IN = new Set(['super_admin', 'admin', 'support', 'user'])
const LOCKED = new Set(['super_admin', 'admin'])

function PermissionPicker({
  all,
  selected,
  onChange,
}: {
  all: string[]
  selected: Set<string>
  onChange: (s: Set<string>) => void
}) {
  return (
    <div className="grid max-h-72 gap-2 overflow-y-auto rounded-md border p-3 sm:grid-cols-2">
      {all.map((name) => (
        <Label key={name} className="font-normal">
          <Checkbox
            checked={selected.has(name)}
            onCheckedChange={(checked) => {
              const next = new Set(selected)
              if (checked === true) next.add(name)
              else next.delete(name)
              onChange(next)
            }}
          />
          <code className="text-xs">{name}</code>
        </Label>
      ))}
    </div>
  )
}

function EditPermissions({ role, all }: { role: Role; all: string[] }) {
  const [selected, setSelected] = useState(new Set(role.permissions.map((p) => p.name)))
  const [assign] = useMutation(AssignPermissionMutation, { refetchQueries: [RolesQuery] })
  return (
    <FormDialog
      trigger={
        <Button variant="outline" size="sm">
          Edit permissions
        </Button>
      }
      title={`Permissions of ${humanize(role.name)}`}
      description="You can only grant permissions you hold yourself."
      onSubmit={() =>
        runAction(
          () =>
            assign({ variables: { roleId: role.id, permissions: [...selected], replace: true } }),
          'Permissions updated',
        )
      }
    >
      <PermissionPicker all={all} selected={selected} onChange={setSelected} />
    </FormDialog>
  )
}

function CreateRole({ all }: { all: string[] }) {
  const [name, setName] = useState('')
  const [description, setDescription] = useState('')
  const [selected, setSelected] = useState(new Set<string>())
  const [create] = useMutation(CreateRoleMutation, { refetchQueries: [RolesQuery] })
  return (
    <FormDialog
      trigger={
        <Button>
          <Plus /> New role
        </Button>
      }
      title="New role"
      submitDisabled={!/^[a-z0-9_-]{2,50}$/.test(name)}
      onSubmit={() =>
        runAction(
          () =>
            create({
              variables: {
                input: { name, description: orNull(description), permissions: [...selected] },
              },
            }),
          'Role created',
        )
      }
    >
      <Field
        label="Name"
        htmlFor="r-name"
        hint="2–50 lowercase letters, digits, _ or -, e.g. billing_support"
      >
        <Input id="r-name" value={name} onChange={(e) => setName(e.target.value.toLowerCase())} />
      </Field>
      <Field label="Description" htmlFor="r-desc">
        <Input id="r-desc" value={description} onChange={(e) => setDescription(e.target.value)} />
      </Field>
      <PermissionPicker all={all} selected={selected} onChange={setSelected} />
    </FormDialog>
  )
}

export default function RolesPage() {
  const superAdmin = useIsSuperAdmin()
  const roles = useQuery(RolesQuery)
  const permissions = useQuery(PermissionsQuery, { variables: { offset: 0, limit: 100 } })
  const [remove] = useMutation(DeleteRoleMutation, { refetchQueries: [RolesQuery] })
  const all = (permissions.data?.permissions.items ?? []).map((p) => p.name)

  return (
    <div>
      <PageHeader
        title="Roles"
        description={
          superAdmin
            ? 'Built-in roles can’t be renamed or deleted.'
            : 'Only Super Admins can change roles.'
        }
        actions={superAdmin ? <CreateRole all={all} /> : null}
      />
      {roles.error ? (
        <ErrorState error={roles.error} onRetry={() => void roles.refetch()} />
      ) : roles.loading && !roles.data ? (
        <ListSkeleton rows={4} />
      ) : !roles.data?.roles.length ? (
        <EmptyState title="No roles" />
      ) : (
        <div className="grid gap-4 lg:grid-cols-2">
          {roles.data.roles.map((role) => (
            <Card key={role.id}>
              <CardHeader>
                <CardTitle className="flex items-center gap-2 text-base">
                  {humanize(role.name)}
                  {BUILT_IN.has(role.name) ? <Badge variant="secondary">Built-in</Badge> : null}
                </CardTitle>
                {role.description ? <CardDescription>{role.description}</CardDescription> : null}
              </CardHeader>
              <CardContent className="space-y-3">
                <div className="flex flex-wrap gap-1">
                  {role.name === 'super_admin' ? (
                    <Badge>All permissions</Badge>
                  ) : role.permissions.length ? (
                    role.permissions.map((p) => (
                      <Badge key={p.id} variant="outline" className="font-mono text-xs">
                        {p.name}
                      </Badge>
                    ))
                  ) : (
                    <span className="text-sm text-muted-foreground">No permissions</span>
                  )}
                </div>
                {superAdmin && !LOCKED.has(role.name) ? (
                  <div className="flex gap-2">
                    <EditPermissions role={role} all={all} />
                    {!BUILT_IN.has(role.name) ? (
                      <ConfirmDialog
                        trigger={
                          <Button variant="ghost" size="sm">
                            <Trash2 /> Delete
                          </Button>
                        }
                        title={`Delete role ${role.name}?`}
                        description="Users with this role must be moved to another role first."
                        confirmLabel="Delete"
                        destructive
                        onConfirm={() =>
                          runAction(() => remove({ variables: { id: role.id } }), 'Role deleted')
                        }
                      />
                    ) : null}
                  </div>
                ) : null}
              </CardContent>
            </Card>
          ))}
        </div>
      )}
    </div>
  )
}
