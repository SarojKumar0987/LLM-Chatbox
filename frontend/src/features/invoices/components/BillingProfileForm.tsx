import { useMutation, useQuery } from '@apollo/client/react'
import { zodResolver } from '@hookform/resolvers/zod'
import { useEffect } from 'react'
import { useForm } from 'react-hook-form'
import { toast } from 'sonner'
import { z } from 'zod'

import { FormField } from '@/components/common/FormField'
import { Spinner } from '@/components/common/Loader'
import { Button } from '@/components/ui/Button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/Card'
import { SaveBillingProfileMutation } from '@/graphql/mutations'
import { BillingProfileQuery } from '@/graphql/queries'
import { errorMessage } from '@/utils/errors'

const optional = (max: number) => z.string().trim().max(max).optional().or(z.literal(''))

const schema = z.object({
  legalName: optional(255),
  email: z.email('Enter a valid email').optional().or(z.literal('')),
  phone: z
    .string()
    .trim()
    .regex(/^\+?[0-9 ()-]{6,20}$/, 'Enter a valid phone number')
    .optional()
    .or(z.literal('')),
  city: optional(100),
  state: optional(100),
  postalCode: optional(20),
  country: z.string().trim().length(2, 'Two-letter country code'),
  gstin: z
    .string()
    .trim()
    .toUpperCase()
    .regex(/^[0-9A-Z]{15}$/, 'GSTIN has 15 characters')
    .optional()
    .or(z.literal('')),
})
type Values = z.infer<typeof schema>

const nullIfEmpty = (v: string | undefined) => (v ? v : null)

export function BillingProfileForm() {
  const { data } = useQuery(BillingProfileQuery)
  const [save] = useMutation(SaveBillingProfileMutation, { refetchQueries: [BillingProfileQuery] })
  const {
    register,
    handleSubmit,
    reset,
    formState: { errors, isSubmitting, isDirty },
  } = useForm<Values>({ resolver: zodResolver(schema), defaultValues: { country: 'IN' } })

  useEffect(() => {
    const p = data?.billingProfile
    if (p) {
      reset({
        legalName: p.legalName ?? '',
        email: p.email ?? '',
        phone: p.phone ?? '',
        city: p.city ?? '',
        state: p.state ?? '',
        postalCode: p.postalCode ?? '',
        country: p.country,
        gstin: p.gstin ?? '',
      })
    }
  }, [data, reset])

  const onSubmit = handleSubmit(async (v) => {
    try {
      await save({
        variables: {
          input: {
            legalName: nullIfEmpty(v.legalName),
            email: nullIfEmpty(v.email),
            phone: nullIfEmpty(v.phone),
            city: nullIfEmpty(v.city),
            state: nullIfEmpty(v.state),
            postalCode: nullIfEmpty(v.postalCode),
            country: v.country.toUpperCase(),
            gstin: nullIfEmpty(v.gstin),
          },
        },
      })
      toast.success('Billing details saved')
    } catch (error) {
      toast.error(errorMessage(error))
    }
  })

  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-base">Billing details</CardTitle>
        <CardDescription>
          Shown on future invoices. No card or bank details are stored.
        </CardDescription>
      </CardHeader>
      <CardContent>
        <form onSubmit={onSubmit} className="grid gap-4 sm:grid-cols-2" noValidate>
          <FormField label="Legal name" error={errors.legalName} {...register('legalName')} />
          <FormField
            label="Billing email"
            type="email"
            error={errors.email}
            {...register('email')}
          />
          <FormField label="Phone" error={errors.phone} {...register('phone')} />
          <FormField label="GSTIN (optional)" error={errors.gstin} {...register('gstin')} />
          <FormField label="City" error={errors.city} {...register('city')} />
          <FormField label="State" error={errors.state} {...register('state')} />
          <FormField label="Postal code" error={errors.postalCode} {...register('postalCode')} />
          <FormField
            label="Country"
            maxLength={2}
            error={errors.country}
            {...register('country')}
          />
          <div className="sm:col-span-2">
            <Button type="submit" disabled={isSubmitting || !isDirty}>
              {isSubmitting ? <Spinner /> : null} Save
            </Button>
          </div>
        </form>
      </CardContent>
    </Card>
  )
}
