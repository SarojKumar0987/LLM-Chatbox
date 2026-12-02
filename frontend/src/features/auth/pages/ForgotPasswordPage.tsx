import { useMutation } from '@apollo/client/react'
import { zodResolver } from '@hookform/resolvers/zod'
import { MailCheck } from 'lucide-react'
import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { Link } from 'react-router-dom'

import { FormField } from '@/components/common/FormField'
import { Spinner } from '@/components/common/Loader'
import { Button } from '@/components/ui/button'
import { ROUTES } from '@/config/constants'
import { AuthCard, FormError } from '@/features/auth/components/AuthCard'
import { forgotPasswordSchema, type ForgotPasswordValues } from '@/features/auth/validation/schemas'
import { ForgotPasswordMutation } from '@/graphql/mutations'
import { errorMessage } from '@/utils/errors'

export default function ForgotPasswordPage() {
  const [forgot] = useMutation(ForgotPasswordMutation)
  const [sent, setSent] = useState<string | null>(null)
  const [formError, setFormError] = useState<string | null>(null)
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<ForgotPasswordValues>({ resolver: zodResolver(forgotPasswordSchema) })

  const onSubmit = handleSubmit(async (input) => {
    setFormError(null)
    try {
      const result = await forgot({ variables: { input } })
      setSent(result.data?.forgotPassword.message ?? 'Check your email for a reset link.')
    } catch (error) {
      setFormError(errorMessage(error))
    }
  })

  return (
    <AuthCard
      title="Reset your password"
      description="We'll email you a link to choose a new password."
      footer={
        <Link to={ROUTES.login} className="underline">
          Back to sign in
        </Link>
      }
    >
      {sent ? (
        <div className="flex flex-col items-center gap-3 text-center" role="status">
          <MailCheck className="size-8 text-muted-foreground" />
          <p className="text-sm">{sent}</p>
        </div>
      ) : (
        <form onSubmit={onSubmit} className="space-y-4" noValidate>
          <FormError message={formError} />
          <FormField
            label="Email"
            type="email"
            autoComplete="email"
            autoFocus
            error={errors.email}
            {...register('email')}
          />
          <Button type="submit" className="w-full" disabled={isSubmitting}>
            {isSubmitting ? <Spinner /> : null} Send reset link
          </Button>
        </form>
      )}
    </AuthCard>
  )
}
