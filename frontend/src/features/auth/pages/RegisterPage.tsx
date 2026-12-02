import { useMutation } from '@apollo/client/react'
import { zodResolver } from '@hookform/resolvers/zod'
import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { Link, useNavigate } from 'react-router-dom'
import { toast } from 'sonner'

import { FormField } from '@/components/common/FormField'
import { Spinner } from '@/components/common/Loader'
import { Button } from '@/components/ui/Button'
import { ROUTES } from '@/config/constants'
import { AuthCard, FormError } from '@/features/auth/components/AuthCard'
import { AuthDivider, GoogleSignInButton } from '@/features/auth/components/GoogleSignInButton'
import { registerSchema, type RegisterValues } from '@/features/auth/validation/schemas'
import { RegisterMutation } from '@/graphql/mutations'
import { useAuth } from '@/hooks/useAuth'
import { errorMessage, fieldErrors } from '@/utils/errors'

export default function RegisterPage() {
  const [registerUser] = useMutation(RegisterMutation)
  const { login, loginWithGoogle } = useAuth()
  const navigate = useNavigate()
  const [formError, setFormError] = useState<string | null>(null)
  const {
    register,
    handleSubmit,
    setError,
    formState: { errors, isSubmitting },
  } = useForm<RegisterValues>({ resolver: zodResolver(registerSchema) })

  const onSubmit = handleSubmit(async ({ email, password, fullName }) => {
    setFormError(null)
    try {
      await registerUser({ variables: { input: { email, password, fullName: fullName || null } } })
    } catch (error) {
      const fields = fieldErrors(error)
      if (fields.password) setError('password', { message: fields.password })
      if (fields.email) setError('email', { message: fields.email })
      setFormError(errorMessage(error, 'Registration failed'))
      return
    }
    try {
      await login({ email, password })
      toast.success('Welcome! Your account is ready.')
      navigate(ROUTES.verifyEmail, { replace: true })
    } catch {
      navigate(ROUTES.login, { replace: true })
    }
  })

  const onGoogle = async (idToken: string) => {
    setFormError(null)
    try {
      const { isNewUser } = await loginWithGoogle(idToken)
      toast.success(isNewUser ? 'Welcome! Your account is ready.' : 'Welcome back!')
      navigate(ROUTES.chat, { replace: true })
    } catch (error) {
      setFormError(errorMessage(error, 'Google sign-up failed'))
    }
  }

  return (
    <AuthCard
      title="Create your account"
      footer={
        <span>
          Already registered?{' '}
          <Link to={ROUTES.login} className="font-medium text-foreground underline">
            Sign in
          </Link>
        </span>
      }
    >
      <div className="space-y-4">
        <FormError message={formError} />
        <GoogleSignInButton
          mode="signup"
          onCredential={onGoogle}
          onError={setFormError}
          disabled={isSubmitting}
        />
        <AuthDivider />
      </div>
      <form onSubmit={onSubmit} className="mt-4 space-y-4" noValidate>
        <FormField
          label="Name (optional)"
          autoComplete="name"
          error={errors.fullName}
          {...register('fullName')}
        />
        <FormField
          label="Email"
          type="email"
          autoComplete="email"
          error={errors.email}
          {...register('email')}
        />
        <FormField
          label="Password"
          type="password"
          autoComplete="new-password"
          hint="8 to 128 characters"
          error={errors.password}
          {...register('password')}
        />
        <FormField
          label="Confirm password"
          type="password"
          autoComplete="new-password"
          error={errors.confirmPassword}
          {...register('confirmPassword')}
        />
        <Button type="submit" className="w-full" disabled={isSubmitting}>
          {isSubmitting ? <Spinner /> : null} Create account
        </Button>
      </form>
    </AuthCard>
  )
}
