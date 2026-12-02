import { useId, type ComponentProps, type ReactNode } from 'react'
import type { FieldError } from 'react-hook-form'

import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'

interface FormFieldProps extends ComponentProps<typeof Input> {
  label: string
  error?: FieldError | string
  hint?: ReactNode
}

export function FormField({ label, error, hint, id, ...props }: FormFieldProps) {
  const generated = useId()
  const inputId = id ?? generated
  const message = typeof error === 'string' ? error : error?.message
  const describedBy = message ? `${inputId}-error` : hint ? `${inputId}-hint` : undefined
  return (
    <div className="space-y-1.5">
      <Label htmlFor={inputId}>{label}</Label>
      <Input
        id={inputId}
        aria-invalid={Boolean(message)}
        aria-describedby={describedBy}
        {...props}
      />
      {message ? (
        <p id={`${inputId}-error`} className="text-sm text-destructive">
          {message}
        </p>
      ) : hint ? (
        <p id={`${inputId}-hint`} className="text-xs text-muted-foreground">
          {hint}
        </p>
      ) : null}
    </div>
  )
}
