import { useMutation } from '@apollo/client/react'
import { zodResolver } from '@hookform/resolvers/zod'
import { BadgeCheck, CircleAlert } from 'lucide-react'
import { useForm } from 'react-hook-form'
import { Link } from 'react-router-dom'
import { toast } from 'sonner'
import { z } from 'zod'

import { FormField } from '@/components/common/FormField'
import { Spinner } from '@/components/common/Loader'
import { PageHeader } from '@/components/common/PageHeader'
import { Avatar, AvatarFallback } from '@/components/ui/avatar'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { ROUTES } from '@/config/constants'
import { UpdateMeMutation } from '@/graphql/mutations'
import { useAuthStore } from '@/stores/authStore'
import { errorMessage } from '@/utils/errors'
import { humanize, initials } from '@/utils/format'

const schema = z.object({ fullName: z.string().trim().max(255, 'At most 255 characters') })

export default function ProfilePage() {
  const user = useAuthStore((s) => s.user)
  const setUser = useAuthStore((s) => s.setUser)
  const [updateMe] = useMutation(UpdateMeMutation)
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting, isDirty },
    reset,
  } = useForm<{ fullName: string }>({
    resolver: zodResolver(schema),
    values: { fullName: user?.fullName ?? '' },
  })
  if (!user) return null

  const onSubmit = handleSubmit(async ({ fullName }) => {
    try {
      const result = await updateMe({ variables: { input: { fullName: fullName || null } } })
      const me = result.data?.updateMe
      if (me) {
        setUser({ ...user, fullName: me.fullName ?? null })
        reset({ fullName: me.fullName ?? '' })
      }
      toast.success('Profile saved')
    } catch (error) {
      toast.error(errorMessage(error))
    }
  })

  return (
    <div className="space-y-6">
      <PageHeader title="Profile" />
      <Card>
        <CardHeader className="flex-row items-center gap-4">
          <Avatar className="size-14">
            <AvatarFallback className="text-lg">
              {initials(user.fullName, user.email)}
            </AvatarFallback>
          </Avatar>
          <div className="min-w-0">
            <CardTitle className="truncate">{user.fullName || user.email}</CardTitle>
            <p className="flex items-center gap-1 text-sm text-muted-foreground">
              {user.email}
              {user.isVerified ? (
                <BadgeCheck className="size-4 text-success" aria-label="Verified" />
              ) : (
                <>
                  <CircleAlert className="size-4 text-warning" aria-label="Not verified" />
                  <Link to={ROUTES.verifyEmail} className="text-xs underline">
                    Verify email
                  </Link>
                </>
              )}
            </p>
            {user.role ? (
              <p className="text-xs text-muted-foreground">Role: {humanize(user.role)}</p>
            ) : null}
          </div>
        </CardHeader>
        <CardContent>
          <form onSubmit={onSubmit} className="max-w-sm space-y-4" noValidate>
            <FormField
              label="Name"
              autoComplete="name"
              error={errors.fullName}
              {...register('fullName')}
            />
            <FormField
              label="Email"
              value={user.email}
              disabled
              readOnly
              hint="Email changes aren’t supported yet."
            />
            <Button type="submit" disabled={isSubmitting || !isDirty}>
              {isSubmitting ? <Spinner /> : null} Save
            </Button>
          </form>
        </CardContent>
      </Card>
    </div>
  )
}
