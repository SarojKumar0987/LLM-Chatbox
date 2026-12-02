import { useMutation, useQuery } from '@apollo/client/react'
import { LogOut, MoreHorizontal, Pencil, UserPlus, UserX } from 'lucide-react'
import { useMemo, useState } from 'react'

import { Can } from '@/components/common/Can'
import { ConfirmDialog } from '@/components/common/ConfirmDialog'
import { DataTable, type TableColumn } from '@/components/common/DataTable'
import { PageHeader } from '@/components/common/PageHeader'
import { StatusBadge } from '@/components/common/StatusBadge'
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
import { PAGE_SIZE, PERMISSIONS } from '@/config/constants'
import { Field, FilterSelect, FormDialog } from '@/features/admin/components/AdminControls'
import { orNull, runAction } from '@/features/admin/utils/adminActions'
import type { SortDirection, UserFieldsFragment, UserSortField } from '@/graphql/generated/graphql'
import {
  CreateUserMutation,
  DeleteUserMutation,
  RevokeUserSessionsMutation,
  UpdateUserMutation,
} from '@/graphql/mutations/admin'
import { AdminUsersQuery, RolesQuery } from '@/graphql/queries/admin'
import { useDebounce } from '@/hooks/useDebounce'
import { useAuthStore } from '@/stores/authStore'
import { downloadCsv } from '@/utils/csv'
import { formatDate, formatRelative, humanize } from '@/utils/format'

type Tri = 'any' | 'yes' | 'no'
const triValue = (v: Tri) => (v === 'any' ? null : v === 'yes')

function EditUserDialog({
  user,
  roles,
  open,
  onOpenChange,
}: {
  user: UserFieldsFragment
  roles: string[]
  open: boolean
  onOpenChange: (o: boolean) => void
}) {
  const [updateUser] = useMutation(UpdateUserMutation, { refetchQueries: [AdminUsersQuery] })
  const [fullName, setFullName] = useState(user.fullName ?? '')
  const [role, setRole] = useState(user.role?.name ?? 'user')
  const [isActive, setIsActive] = useState(user.isActive)
  const [isVerified, setIsVerified] = useState(user.isVerified)
  return (
    <FormDialog
      open={open}
      onOpenChange={onOpenChange}
      title={`Edit ${user.email}`}
      description="Role changes can’t grant permissions you don’t hold; only Super Admins manage Super Admins."
      onSubmit={() =>
        runAction(
          () =>
            updateUser({
              variables: {
                id: user.id,
                input: {
                  fullName: fullName.trim() || null,
                  role: role !== user.role?.name ? role : null,
                  isActive: isActive !== user.isActive ? isActive : null,
                  isVerified: isVerified !== user.isVerified ? isVerified : null,
                },
              },
            }),
          'User updated',
        )
      }
    >
      <Field label="Name" htmlFor="u-name">
        <Input
          id="u-name"
          value={fullName}
          onChange={(e) => setFullName(e.target.value)}
          maxLength={255}
        />
      </Field>
      <Field label="Role">
        <FilterSelect
          label="Role"
          value={role}
          onChange={setRole}
          options={roles.map((r) => ({ value: r, label: humanize(r) }))}
          className="w-full"
        />
      </Field>
      <div className="flex gap-6">
        <Label className="font-normal">
          <Checkbox checked={isActive} onCheckedChange={(v) => setIsActive(v === true)} /> Active
        </Label>
        <Label className="font-normal">
          <Checkbox checked={isVerified} onCheckedChange={(v) => setIsVerified(v === true)} /> Email
          verified
        </Label>
      </div>
    </FormDialog>
  )
}

function CreateUserDialog({ roles }: { roles: string[] }) {
  const [createUser] = useMutation(CreateUserMutation, { refetchQueries: [AdminUsersQuery] })
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [fullName, setFullName] = useState('')
  const [role, setRole] = useState('user')
  return (
    <FormDialog
      trigger={
        <Button>
          <UserPlus /> Add user
        </Button>
      }
      title="Add user"
      submitDisabled={!email || password.length < 8}
      onSubmit={() =>
        runAction(
          () =>
            createUser({
              variables: {
                input: { email, password, fullName: orNull(fullName), role, isActive: true },
              },
            }),
          'User created',
        )
      }
    >
      <Field label="Email" htmlFor="c-email">
        <Input
          id="c-email"
          type="email"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          required
        />
      </Field>
      <Field
        label="Temporary password"
        htmlFor="c-pass"
        hint="8+ characters; share it securely and ask them to change it."
      >
        <Input
          id="c-pass"
          type="password"
          autoComplete="new-password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          minLength={8}
          required
        />
      </Field>
      <Field label="Name" htmlFor="c-name">
        <Input id="c-name" value={fullName} onChange={(e) => setFullName(e.target.value)} />
      </Field>
      <Field label="Role">
        <FilterSelect
          label="Role"
          value={role}
          onChange={setRole}
          options={roles.map((r) => ({ value: r, label: humanize(r) }))}
          className="w-full"
        />
      </Field>
    </FormDialog>
  )
}

function UserActions({ user, roles }: { user: UserFieldsFragment; roles: string[] }) {
  const me = useAuthStore((s) => s.user?.id)
  const [editing, setEditing] = useState(false)
  const [revoking, setRevoking] = useState(false)
  const [deactivating, setDeactivating] = useState(false)
  const [revoke] = useMutation(RevokeUserSessionsMutation)
  const [deactivate] = useMutation(DeleteUserMutation, { refetchQueries: [AdminUsersQuery] })
  const self = user.id === me
  return (
    <>
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <Button variant="ghost" size="icon" aria-label={`Actions for ${user.email}`}>
            <MoreHorizontal />
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end">
          <DropdownMenuItem onSelect={() => setEditing(true)}>
            <Pencil /> Edit
          </DropdownMenuItem>
          <DropdownMenuItem onSelect={() => setRevoking(true)}>
            <LogOut /> Sign out everywhere
          </DropdownMenuItem>
          {!self && user.isActive ? (
            <>
              <DropdownMenuSeparator />
              <DropdownMenuItem variant="destructive" onSelect={() => setDeactivating(true)}>
                <UserX /> Deactivate
              </DropdownMenuItem>
            </>
          ) : null}
        </DropdownMenuContent>
      </DropdownMenu>
      {editing ? (
        <EditUserDialog user={user} roles={roles} open={editing} onOpenChange={setEditing} />
      ) : null}
      <ConfirmDialog
        open={revoking}
        onOpenChange={setRevoking}
        title="Sign this user out everywhere?"
        description="Their refresh tokens are revoked; open sessions end when the access token expires."
        confirmLabel="Sign out"
        onConfirm={() =>
          runAction(() => revoke({ variables: { userId: user.id } }), 'Sessions revoked')
        }
      />
      <ConfirmDialog
        open={deactivating}
        onOpenChange={setDeactivating}
        title={`Deactivate ${user.email}?`}
        description="The account can’t sign in and is signed out everywhere. Its history is kept; reactivate it by editing the user."
        confirmLabel="Deactivate"
        destructive
        onConfirm={() =>
          runAction(() => deactivate({ variables: { id: user.id } }), 'User deactivated')
        }
      />
    </>
  )
}

export default function UsersPage() {
  const [search, setSearch] = useState('')
  const [role, setRole] = useState('any')
  const [active, setActive] = useState<Tri>('any')
  const [verified, setVerified] = useState<Tri>('any')
  const [sort, setSort] = useState<`${UserSortField}:${SortDirection}`>('CREATED_AT:DESC')
  const [offset, setOffset] = useState(0)
  const q = useDebounce(search.trim())
  const roles = useQuery(RolesQuery)
  const roleNames = useMemo(() => (roles.data?.roles ?? []).map((r) => r.name), [roles.data])
  const [field, direction] = sort.split(':') as [UserSortField, SortDirection]
  const { data, loading, error, refetch } = useQuery(AdminUsersQuery, {
    variables: {
      filter: {
        search: q || null,
        role: role === 'any' ? null : role,
        isActive: triValue(active),
        isVerified: triValue(verified),
      },
      sort: { field, direction },
      offset,
      limit: PAGE_SIZE,
    },
  })
  const resetPage =
    <T,>(set: (v: T) => void) =>
    (v: T) => {
      set(v)
      setOffset(0)
    }

  const columns = useMemo<TableColumn<UserFieldsFragment>[]>(
    () => [
      {
        id: 'user',
        header: 'User',
        accessorFn: (u) => u.email,
        cell: ({ row }) => (
          <div>
            <p className="font-medium">{row.original.fullName || '—'}</p>
            <p className="text-xs text-muted-foreground">{row.original.email}</p>
          </div>
        ),
      },
      {
        id: 'role',
        header: 'Role',
        accessorFn: (u) => u.role?.name ?? '',
        cell: ({ row }) => humanize(row.original.role?.name),
      },
      {
        id: 'status',
        header: 'Status',
        accessorFn: (u) => (u.isActive ? 1 : 0),
        cell: ({ row }) => (
          <div className="flex flex-wrap gap-1">
            <StatusBadge status={row.original.isActive ? 'ACTIVE' : 'CANCELLED'} />
            {row.original.isVerified ? null : (
              <StatusBadge status="PENDING" className="opacity-80" />
            )}
          </div>
        ),
      },
      {
        id: 'login',
        header: 'Last sign-in',
        accessorFn: (u) => u.lastLoginAt ?? '',
        cell: ({ row }) => formatRelative(row.original.lastLoginAt),
      },
      {
        id: 'joined',
        header: 'Joined',
        accessorFn: (u) => u.createdAt,
        cell: ({ row }) => formatDate(row.original.createdAt),
      },
      {
        id: 'actions',
        header: '',
        enableSorting: false,
        cell: ({ row }) => (
          <Can permission={PERMISSIONS.usersWrite}>
            <UserActions user={row.original} roles={roleNames} />
          </Can>
        ),
      },
    ],
    [roleNames],
  )

  const tri = [
    { value: 'any' as const, label: 'Any' },
    { value: 'yes' as const, label: 'Yes' },
    { value: 'no' as const, label: 'No' },
  ]
  const items = data?.users.items ?? []
  return (
    <div>
      <PageHeader
        title="Users"
        actions={
          <Can permission={PERMISSIONS.usersWrite}>
            <CreateUserDialog roles={roleNames} />
          </Can>
        }
      />
      <DataTable
        columns={columns}
        data={items}
        loading={loading}
        error={error}
        onRetry={() => void refetch()}
        getRowId={(u) => u.id}
        search={{
          value: search,
          onChange: resetPage(setSearch),
          placeholder: 'Search email or name',
        }}
        toolbar={
          <>
            <FilterSelect
              label="Role"
              value={role}
              onChange={resetPage(setRole)}
              options={[
                { value: 'any', label: 'All roles' },
                ...roleNames.map((r) => ({ value: r, label: humanize(r) })),
              ]}
            />
            <FilterSelect
              label="Active"
              value={active}
              onChange={resetPage(setActive)}
              options={tri.map((t) => ({ ...t, label: `Active: ${t.label}` }))}
              className="w-36"
            />
            <FilterSelect
              label="Verified"
              value={verified}
              onChange={resetPage(setVerified)}
              options={tri.map((t) => ({ ...t, label: `Verified: ${t.label}` }))}
              className="w-36"
            />
            <FilterSelect
              label="Sort"
              value={sort}
              onChange={resetPage(setSort)}
              className="w-44"
              options={[
                { value: 'CREATED_AT:DESC', label: 'Newest' },
                { value: 'CREATED_AT:ASC', label: 'Oldest' },
                { value: 'LAST_LOGIN_AT:DESC', label: 'Recently active' },
                { value: 'EMAIL:ASC', label: 'Email A–Z' },
                { value: 'FULL_NAME:ASC', label: 'Name A–Z' },
              ]}
            />
          </>
        }
        onExport={() =>
          downloadCsv(
            'users.csv',
            ['email', 'name', 'role', 'active', 'verified', 'last_login', 'joined'],
            items.map((u) => [
              u.email,
              u.fullName,
              u.role?.name,
              u.isActive,
              u.isVerified,
              u.lastLoginAt,
              u.createdAt,
            ]),
          )
        }
        pagination={{
          offset,
          limit: PAGE_SIZE,
          total: data?.users.total ?? 0,
          onChange: setOffset,
        }}
      />
    </div>
  )
}
