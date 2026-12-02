import { useMutation } from '@apollo/client/react'
import { zodResolver } from '@hookform/resolvers/zod'
import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { toast } from 'sonner'

import { FormField } from '@/components/common/FormField'
import { Spinner } from '@/components/common/Loader'
import { Button } from '@/components/ui/Button'
import { ROUTES } from '@/config/constants'
import { AuthCard, FormError } from '@/features/auth/components/AuthCard'
import { resetPasswordSchema, type ResetPasswordValues } from '@/features/auth/validation/schemas'
import { ResetPasswordMutation } from '@/graphql/mutations'
import { errorMessage } from '@/utils/errors'

export default function ResetPasswordPage() {
  const [params] = useSearchParams()
  const token = params.get('token') ?? ''
  const [reset] = useMutation(ResetPasswordMutation)
  const navigate = useNavigate()
  const [formError, setFormError] = useState<string | null>(null)
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<ResetPasswordValues>({ resolver: zodResolver(resetPasswordSchema) })

  const onSubmit = handleSubmit(async ({ newPassword }) => {
    setFormError(null)
    try {
      await reset({ variables: { input: { token, newPassword } } })
      toast.success('Password changed. Sign in with your new password.')
      navigate(ROUTES.login, { replace: true })
    } catch (error) {
      setFormError(errorMessage(error))
    }
  })

  if (!token) {
    return (
      <AuthCard title="Invalid link" description="This reset link is incomplete.">
        <Button asChild className="w-full">
          <Link to={ROUTES.forgotPassword}>Request a new link</Link>
        </Button>
      </AuthCard>
    )
  }

  return (
    <AuthCard title="Choose a new password">
      <form onSubmit={onSubmit} className="space-y-4" noValidate>
        <FormError message={formError} />
        <FormField
          label="New password"
          type="password"
          autoComplete="new-password"
          autoFocus
          hint="8 to 128 characters"
          error={errors.newPassword}
          {...register('newPassword')}
        />
        <FormField
          label="Confirm password"
          type="password"
          autoComplete="new-password"
          error={errors.confirmPassword}
          {...register('confirmPassword')}
        />
        <Button type="submit" className="w-full" disabled={isSubmitting}>
          {isSubmitting ? <Spinner /> : null} Change password
        </Button>
      </form>
    </AuthCard>
  )
}
