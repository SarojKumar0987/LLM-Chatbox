import { useMutation } from '@apollo/client/react'
import { useCallback, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { toast } from 'sonner'

import { ROUTES } from '@/config/constants'
import type {
  CheckoutMutation as CheckoutResult,
  PaymentProvider,
} from '@/graphql/generated/graphql'
import {
  CheckoutMutation,
  RenewalCheckoutMutation,
  VerifyRazorpayMutation,
} from '@/graphql/mutations'
import { EntitlementsQuery, PaymentsQuery, SubscriptionOverviewQuery } from '@/graphql/queries'
import { useAuthStore } from '@/stores/authStore'
import { errorMessage } from '@/utils/errors'

type Checkout = CheckoutResult['checkout']

interface RazorpayResponse {
  razorpay_payment_id: string
  razorpay_signature: string
  razorpay_order_id?: string
  razorpay_subscription_id?: string
}

interface RazorpayInstance {
  open: () => void
  on: (
    event: 'payment.failed',
    handler: (response: { error?: { description?: string } }) => void,
  ) => void
}

declare global {
  interface Window {
    Razorpay?: new (options: Record<string, unknown>) => RazorpayInstance
  }
}

const RAZORPAY_SCRIPT = 'https://checkout.razorpay.com/v1/checkout.js'

function loadRazorpay(): Promise<void> {
  if (window.Razorpay) return Promise.resolve()
  return new Promise((resolve, reject) => {
    const script = document.createElement('script')
    script.src = RAZORPAY_SCRIPT
    script.async = true
    script.onload = () => resolve()
    script.onerror = () => reject(new Error('Could not load Razorpay Checkout'))
    document.head.appendChild(script)
  })
}

function record(value: unknown): Record<string, unknown> {
  return value && typeof value === 'object' ? (value as Record<string, unknown>) : {}
}

/** Starts a checkout. Prices, tax and the order come from the server (the amount shown is
 * the server's); the subscription only activates after the server verifies the payment. */
export function useCheckout() {
  const navigate = useNavigate()
  const [busy, setBusy] = useState(false)
  const refetchQueries = [SubscriptionOverviewQuery, PaymentsQuery, EntitlementsQuery]
  const [checkout] = useMutation(CheckoutMutation)
  const [renewalCheckout] = useMutation(RenewalCheckoutMutation)
  const [verifyRazorpay] = useMutation(VerifyRazorpayMutation, { refetchQueries })

  const openGateway = useCallback(
    async (result: Checkout) => {
      const data = record(result.clientData)
      if (result.provider === 'STRIPE') {
        const url = data.checkout_url
        if (typeof url !== 'string' || !url.startsWith('https://')) {
          throw new Error('Stripe Checkout is unavailable')
        }
        window.location.assign(url)
        return
      }
      await loadRazorpay()
      if (!window.Razorpay) throw new Error('Razorpay Checkout is unavailable')
      const user = useAuthStore.getState().user
      const { key_id: key, ...options } = data
      const razorpay = new window.Razorpay({
        ...options,
        key,
        prefill: { email: user?.email, name: user?.fullName ?? undefined, ...record(data.prefill) },
        handler: async (response: RazorpayResponse) => {
          try {
            const verified = await verifyRazorpay({
              variables: {
                input: {
                  razorpayPaymentId: response.razorpay_payment_id,
                  razorpaySignature: response.razorpay_signature,
                  razorpayOrderId: response.razorpay_order_id ?? null,
                  razorpaySubscriptionId: response.razorpay_subscription_id ?? null,
                },
              },
            })
            navigate(ROUTES.billingSuccess, {
              state: { paymentId: verified.data?.verifyRazorpayPayment.id },
            })
          } catch (error) {
            navigate(ROUTES.billingFailed, { state: { reason: errorMessage(error) } })
          }
        },
        modal: {
          ondismiss: () => toast.info('Payment not completed. You can retry from Payments.'),
        },
      })
      razorpay.on('payment.failed', (response) => {
        navigate(ROUTES.billingFailed, { state: { reason: response.error?.description } })
      })
      razorpay.open()
    },
    [navigate, verifyRazorpay],
  )

  const start = useCallback(
    async (
      request:
        | { kind: 'plan'; planId: string; provider: PaymentProvider; autoRenew: boolean }
        | { kind: 'renewal'; provider: PaymentProvider; autoRenew: boolean },
    ) => {
      setBusy(true)
      const idempotencyKey = crypto.randomUUID()
      try {
        const result =
          request.kind === 'plan'
            ? (
                await checkout({
                  variables: {
                    input: {
                      planId: request.planId,
                      provider: request.provider,
                      autoRenew: request.autoRenew,
                    },
                    idempotencyKey,
                  },
                })
              ).data?.checkout
            : (
                await renewalCheckout({
                  variables: {
                    input: { provider: request.provider, autoRenew: request.autoRenew },
                    idempotencyKey,
                  },
                })
              ).data?.renewalCheckout
        if (!result) throw new Error('Checkout could not start')
        await openGateway(result)
      } catch (error) {
        toast.error(errorMessage(error, 'Checkout failed'))
      } finally {
        setBusy(false)
      }
    },
    [checkout, openGateway, renewalCheckout],
  )

  return { start, busy }
}
