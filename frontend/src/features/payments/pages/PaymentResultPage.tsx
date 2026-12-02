import { useMutation } from '@apollo/client/react'
import { CheckCircle2, CircleSlash, XCircle } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { Link, useLocation, useSearchParams } from 'react-router-dom'

import { Spinner } from '@/components/common/Loader'
import { Button } from '@/components/ui/Button'
import { ROUTES } from '@/config/constants'
import { ConfirmStripeMutation } from '@/graphql/mutations'
import { EntitlementsQuery, PaymentsQuery, SubscriptionOverviewQuery } from '@/graphql/queries'
import { errorMessage } from '@/utils/errors'
import { humanize } from '@/utils/format'

function Result({
  icon,
  title,
  text,
}: {
  icon: React.ReactNode
  title: string
  text: React.ReactNode
}) {
  return (
    <div className="mx-auto flex max-w-md flex-col items-center gap-4 py-16 text-center">
      {icon}
      <h1 className="text-2xl font-semibold">{title}</h1>
      <p className="text-muted-foreground">{text}</p>
      <div className="flex gap-2">
        <Button asChild>
          <Link to={ROUTES.subscription}>View subscription</Link>
        </Button>
        <Button asChild variant="outline">
          <Link to={ROUTES.chat}>Back to chat</Link>
        </Button>
      </div>
    </div>
  )
}

/** Stripe returns here with ?session_id=...; the server fetches the session from Stripe
 * and activates the plan only if it was paid. Razorpay payments arrive already verified. */
export function PaymentSuccessPage() {
  const [params] = useSearchParams()
  const sessionId = params.get('session_id')
  const [confirm] = useMutation(ConfirmStripeMutation, {
    refetchQueries: [SubscriptionOverviewQuery, PaymentsQuery, EntitlementsQuery],
  })
  const [state, setState] = useState<{ status: string | null; error: string | null }>({
    status: sessionId ? null : 'SUCCESS',
    error: null,
  })
  const started = useRef(false)

  useEffect(() => {
    if (!sessionId || started.current) return
    started.current = true
    confirm({ variables: { sessionId } }).then(
      (r) => setState({ status: r.data?.confirmStripePayment.status ?? null, error: null }),
      (e: unknown) => setState({ status: null, error: errorMessage(e) }),
    )
  }, [confirm, sessionId])

  if (state.error) {
    return (
      <Result
        icon={<XCircle className="size-12 text-destructive" />}
        title="We couldn’t confirm the payment"
        text={state.error}
      />
    )
  }
  if (!state.status) {
    return (
      <div className="flex flex-col items-center gap-3 py-16" role="status">
        <Spinner className="size-6" />
        <p className="text-muted-foreground">Confirming your payment…</p>
      </div>
    )
  }
  if (state.status === 'SUCCESS') {
    return (
      <Result
        icon={<CheckCircle2 className="size-12 text-success" />}
        title="Payment successful"
        text="Your plan is active. A receipt and invoice are in your account."
      />
    )
  }
  return (
    <Result
      icon={<Spinner className="size-10" />}
      title={`Payment ${humanize(state.status).toLowerCase()}`}
      text="The payment is still being confirmed. Your plan activates as soon as it is; check Payments in a minute."
    />
  )
}

export function PaymentCancelledPage() {
  return (
    <Result
      icon={<CircleSlash className="size-12 text-muted-foreground" />}
      title="Payment cancelled"
      text="Nothing was charged. You can try again from the plans page."
    />
  )
}

export function PaymentFailedPage() {
  const reason = (useLocation().state as { reason?: string } | null)?.reason
  return (
    <Result
      icon={<XCircle className="size-12 text-destructive" />}
      title="Payment failed"
      text={reason || 'The payment didn’t go through. No plan change was made.'}
    />
  )
}
