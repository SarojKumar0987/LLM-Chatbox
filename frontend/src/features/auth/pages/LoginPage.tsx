import { zodResolver } from '@hookform/resolvers/zod'
import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { toast } from 'sonner'

import { Spinner } from '@/components/common/Loader'
import { ROUTES } from '@/config/constants'
import { env } from '@/config/env'
import { FormError } from '@/features/auth/components/AuthCard'
import { GoogleSignInButton } from '@/features/auth/components/GoogleSignInButton'
import { loginSchema, type LoginValues } from '@/features/auth/validation/schemas'
import { useAuth } from '@/hooks/useAuth'
import { cn } from '@/lib/utils'
import { errorMessage } from '@/utils/errors'

const pillInput =
  'h-14 w-full rounded-full border border-border bg-background px-6 text-base outline-none transition-colors placeholder:text-muted-foreground focus:border-foreground/50 focus:ring-2 focus:ring-ring/30 aria-[invalid=true]:border-destructive'

export default function LoginPage() {
  const { login, loginWithGoogle } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const from = (location.state as { from?: string } | null)?.from ?? ROUTES.chat
  const [formError, setFormError] = useState<string | null>(null)
  const [step, setStep] = useState<'email' | 'password'>('email')
  const {
    register,
    handleSubmit,
    trigger,
    getValues,
    setFocus,
    formState: { errors, isSubmitting },
  } = useForm<LoginValues>({ resolver: zodResolver(loginSchema) })

  const onContinue = async () => {
    setFormError(null)
    if (!(await trigger('email'))) return
    setStep('password')
    setTimeout(() => setFocus('password'), 0)
  }

  const onSubmit = handleSubmit(async (values) => {
    setFormError(null)
    try {
      await login(values)
      navigate(from, { replace: true })
    } catch (error) {
      setFormError(errorMessage(error, 'Sign-in failed'))
    }
  })

  const onGoogle = async (idToken: string) => {
    setFormError(null)
    try {
      const { isNewUser } = await loginWithGoogle(idToken)
      if (isNewUser) toast.success('Welcome! Your account is ready.')
      navigate(from, { replace: true })
    } catch (error) {
      setFormError(errorMessage(error, 'Google sign-in failed'))
    }
  }

  return (
    <div className="w-full space-y-5">
      <h1 className="pb-3 text-center text-4xl font-normal tracking-tight sm:text-[2.75rem] sm:leading-tight">
        Log in or sign up
      </h1>

      <FormError message={formError} />

      {env.googleClientId ? (
        <>
          <GoogleSignInButton
            mode="signin"
            onCredential={onGoogle}
            onError={setFormError}
            disabled={isSubmitting}
          />
          <div className="flex items-center gap-4 text-xs uppercase text-muted-foreground">
            <span className="h-px flex-1 bg-border" />
            or
            <span className="h-px flex-1 bg-border" />
          </div>
        </>
      ) : null}

      <form
        onSubmit={step === 'email' ? (e) => (e.preventDefault(), void onContinue()) : onSubmit}
        className="space-y-4"
        noValidate
      >
        <div className="space-y-1.5">
          <label htmlFor="login-email" className="sr-only">
            Email
          </label>
          <div className="relative">
            <input
              id="login-email"
              type="email"
              autoComplete="email"
              autoFocus
              placeholder="Email address"
              readOnly={step === 'password'}
              aria-invalid={Boolean(errors.email)}
              aria-describedby={errors.email ? 'login-email-error' : undefined}
              className={cn(pillInput, step === 'password' && 'pr-20 text-muted-foreground')}
              {...register('email')}
            />
            {step === 'password' ? (
              <button
                type="button"
                onClick={() => {
                  setStep('email')
                  setFormError(null)
                  setTimeout(() => setFocus('email'), 0)
                }}
                className="absolute inset-y-0 right-5 text-sm font-medium text-foreground underline-offset-4 hover:underline"
              >
                Edit
              </button>
            ) : null}
          </div>
          {errors.email ? (
            <p id="login-email-error" className="px-6 text-sm text-destructive">
              {errors.email.message}
            </p>
          ) : null}
        </div>

        {step === 'password' ? (
          <div className="space-y-1.5">
            <label htmlFor="login-password" className="sr-only">
              Password
            </label>
            <input
              id="login-password"
              type="password"
              autoComplete="current-password"
              placeholder="Password"
              aria-invalid={Boolean(errors.password)}
              aria-describedby={errors.password ? 'login-password-error' : undefined}
              className={pillInput}
              {...register('password')}
            />
            {errors.password ? (
              <p id="login-password-error" className="px-6 text-sm text-destructive">
                {errors.password.message}
              </p>
            ) : null}
            <div className="flex justify-end px-6">
              <Link
                to={ROUTES.forgotPassword}
                state={{ email: getValues('email') }}
                className="text-sm text-muted-foreground underline-offset-4 hover:underline"
              >
                Forgot password?
              </Link>
            </div>
          </div>
        ) : null}

        <button
          type="submit"
          disabled={isSubmitting}
          className="flex h-14 w-full items-center justify-center gap-2 rounded-full bg-foreground text-base font-semibold text-background transition-opacity hover:opacity-90 disabled:opacity-60"
        >
          {isSubmitting ? <Spinner /> : null}
          {step === 'email' ? 'Continue' : 'Log in'}
        </button>
      </form>

      <p className="text-center text-sm text-muted-foreground">
        Don&apos;t have an account?{' '}
        <Link
          to={ROUTES.register}
          className="font-medium text-foreground underline-offset-4 hover:underline"
        >
          Sign up
        </Link>
      </p>
    </div>
  )
}
