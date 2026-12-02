import { useState, type ReactNode } from 'react'

import { Spinner } from '@/components/common/Loader'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from '@/components/ui/dialog'
import { Label } from '@/components/ui/label'
import { Switch } from '@/components/ui/switch'
import { useCheckout } from '@/features/payments/hooks/useCheckout'
import type { PaymentProvider } from '@/graphql/generated/graphql'
import { cn } from '@/lib/utils'

const PROVIDERS: { value: PaymentProvider; label: string; hint: string }[] = [
  { value: 'RAZORPAY', label: 'Razorpay', hint: 'UPI, cards, netbanking (India)' },
  { value: 'STRIPE', label: 'Stripe', hint: 'International cards' },
]

/** Choose a gateway and auto-renew, then hand over to the gateway's own checkout. The
 * final amount (with GST) is shown by the gateway, as computed by the server. */
export function CheckoutDialog({
  trigger,
  title,
  description,
  planId,
}: {
  trigger: ReactNode
  title: string
  description?: ReactNode
  planId?: string
}) {
  const [open, setOpen] = useState(false)
  const [provider, setProvider] = useState<PaymentProvider>('RAZORPAY')
  const [autoRenew, setAutoRenew] = useState(false)
  const { start, busy } = useCheckout()

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>{trigger}</DialogTrigger>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{title}</DialogTitle>
          {description ? <DialogDescription>{description}</DialogDescription> : null}
        </DialogHeader>
        <fieldset className="space-y-2">
          <legend className="mb-2 text-sm font-medium">Pay with</legend>
          {PROVIDERS.map((p) => (
            <label
              key={p.value}
              className={cn(
                'flex cursor-pointer items-center gap-3 rounded-lg border p-3',
                provider === p.value && 'border-primary bg-accent',
              )}
            >
              <input
                type="radio"
                name="provider"
                value={p.value}
                checked={provider === p.value}
                onChange={() => setProvider(p.value)}
                className="accent-primary"
              />
              <span>
                <span className="block text-sm font-medium">{p.label}</span>
                <span className="block text-xs text-muted-foreground">{p.hint}</span>
              </span>
            </label>
          ))}
        </fieldset>
        <div className="flex items-center justify-between rounded-lg border p-3">
          <Label htmlFor="auto-renew" className="flex-col items-start gap-0.5">
            <span>Renew automatically</span>
            <span className="text-xs font-normal text-muted-foreground">
              Sets up a mandate; cancel any time.
            </span>
          </Label>
          <Switch id="auto-renew" checked={autoRenew} onCheckedChange={setAutoRenew} />
        </div>
        <DialogFooter>
          <Button variant="ghost" onClick={() => setOpen(false)} disabled={busy}>
            Cancel
          </Button>
          <Button
            disabled={busy}
            onClick={() =>
              void start(
                planId
                  ? { kind: 'plan', planId, provider, autoRenew }
                  : { kind: 'renewal', provider, autoRenew },
              ).then(() => setOpen(false))
            }
          >
            {busy ? <Spinner /> : null} Continue to payment
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
