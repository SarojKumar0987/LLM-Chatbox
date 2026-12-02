import { useMutation } from '@apollo/client/react'
import { BadgeCheck, Clock, MailQuestion, ShieldAlert } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { toast } from 'sonner'

import { Spinner } from '@/components/common/Loader'
import { Button } from '@/components/ui/button'
import { ROUTES } from '@/config/constants'
import { AuthCard } from '@/features/auth/components/AuthCard'
import { RequestEmailVerificationMutation, VerifyEmailMutation } from '@/graphql/mutations'
import { useAuthStore } from '@/stores/authStore'
import { errorMessage } from '@/utils/errors'

export function UnauthorizedPage() {
  return (
    <div className="flex min-h-full items-center justify-center p-4">
      <div className="max-w-sm space-y-4 text-center">
        <ShieldAlert className="mx-auto size-10 text-muted-foreground" />
        <h1 className="text-xl font-semibold">You don't have access</h1>
        <p className="text-sm text-muted-foreground">
          Your account doesn't have permission to view this page. Ask an administrator if you need
          access.
        </p>
        <Button asChild>
          <Link to={ROUTES.chat}>Back to chat</Link>
        </Button>
      </div>
    </div>
  )
}

export function SessionExpiredPage() {
  return (
    <AuthCard title="Session expired" description="For your security, please sign in again.">
      <div className="flex flex-col items-center gap-4">
        <Clock className="size-8 text-muted-foreground" />
        <Button asChild className="w-full">
          <Link to={ROUTES.login}>Sign in</Link>
        </Button>
      </div>
    </AuthCard>
  )
}

type VerifyState = 'idle' | 'verifying' | 'verified' | 'failed'

/** /verify-email?token=... (the emailed link) confirms the address; without a token,
 * signed-in users can ask for a new link. Public: the link may open in a tab without a
 * session (refresh tokens are per tab). */
export function VerifyEmailPage() {
  const [params] = useSearchParams()
  const token = params.get('token')
  const user = useAuthStore((s) => s.user)
  const status = useAuthStore((s) => s.status)
  const [verify] = useMutation(VerifyEmailMutation)
  const [requestLink, requestState] = useMutation(RequestEmailVerificationMutation)
  const [state, setState] = useState<VerifyState>(token ? 'verifying' : 'idle')
  const [error, setError] = useState<string | null>(null)
  const started = useRef(false)

  useEffect(() => {
    if (!token || started.current) return
    started.current = true
    verify({ variables: { token } })
      .then(() => {
        setState('verified')
        const current = useAuthStore.getState().user
        if (current) useAuthStore.getState().setUser({ ...current, isVerified: true })
      })
      .catch((e: unknown) => {
        setState('failed')
        setError(errorMessage(e))
      })
  }, [token, verify])

  const sendLink = async () => {
    try {
      const result = await requestLink()
      toast.success(result.data?.requestEmailVerification.message ?? 'Verification link sent')
    } catch (e) {
      toast.error(errorMessage(e))
    }
  }

  const verified = state === 'verified' || (state === 'idle' && user?.isVerified)
  const signedIn = status === 'authenticated'
  return (
    <AuthCard
      title={
        state === 'verifying'
          ? 'Verifying your email…'
          : verified
            ? 'Email verified'
            : state === 'failed'
              ? 'Link not valid'
              : 'Verify your email'
      }
      description={user?.email}
    >
      <div className="space-y-4 text-center">
        {state === 'verifying' ? (
          <Spinner className="mx-auto size-8" />
        ) : verified ? (
          <BadgeCheck className="mx-auto size-8 text-success" />
        ) : (
          <MailQuestion className="mx-auto size-8 text-muted-foreground" />
        )}
        {state === 'failed' ? (
          <p role="alert" className="text-sm text-destructive">
            {error}
          </p>
        ) : null}
        {!verified && state !== 'verifying' ? (
          <p className="text-sm text-muted-foreground">
            {signedIn
              ? 'We can email you a link to confirm your address.'
              : 'Sign in to request a new verification link.'}
          </p>
        ) : null}
        {!verified && state !== 'verifying' && signedIn ? (
          <Button className="w-full" onClick={sendLink} disabled={requestState.loading}>
            {requestState.loading ? <Spinner /> : null}
            Send verification link
          </Button>
        ) : null}
        <Button asChild variant={verified ? 'default' : 'outline'} className="w-full">
          <Link to={signedIn ? ROUTES.chat : ROUTES.login}>
            {signedIn ? 'Continue to chat' : 'Sign in'}
          </Link>
        </Button>
      </div>
    </AuthCard>
  )
}

export function NotFoundPage() {
  return (
    <div className="flex min-h-full items-center justify-center p-4 text-center">
      <div className="space-y-3">
        <p className="text-5xl font-semibold">404</p>
        <p className="text-muted-foreground">This page doesn't exist.</p>
        <Button asChild variant="outline">
          <Link to={ROUTES.home}>Go home</Link>
        </Button>
      </div>
    </div>
  )
}
