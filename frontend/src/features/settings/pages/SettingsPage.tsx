import { useMutation } from '@apollo/client/react'
import { zodResolver } from '@hookform/resolvers/zod'
import { Monitor, Moon, Sun } from 'lucide-react'
import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { toast } from 'sonner'

import { ConfirmDialog } from '@/components/common/ConfirmDialog'
import { FormField } from '@/components/common/FormField'
import { Spinner } from '@/components/common/Loader'
import { PageHeader } from '@/components/common/PageHeader'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { FormError } from '@/features/auth/components/AuthCard'
import { changePasswordSchema, type ChangePasswordValues } from '@/features/auth/validation/schemas'
import { ChangePasswordMutation, LogoutAllMutation } from '@/graphql/mutations'
import { useAuth } from '@/hooks/useAuth'
import { useTheme } from '@/hooks/useTheme'
import { cn } from '@/lib/utils'
import type { ThemePreference } from '@/stores/themeStore'
import { errorMessage } from '@/utils/errors'

function ChangePasswordCard() {
  const [changePassword] = useMutation(ChangePasswordMutation)
  const { logout } = useAuth()
  const [formError, setFormError] = useState<string | null>(null)
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<ChangePasswordValues>({ resolver: zodResolver(changePasswordSchema) })

  const onSubmit = handleSubmit(async ({ currentPassword, newPassword }) => {
    setFormError(null)
    try {
      await changePassword({ variables: { input: { currentPassword, newPassword } } })
      // The backend signs out every session after a password change.
      toast.success('Password changed. Please sign in again.')
      await logout()
    } catch (error) {
      setFormError(errorMessage(error))
    }
  })

  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-base">Change password</CardTitle>
        <CardDescription>You’ll be signed out everywhere afterwards.</CardDescription>
      </CardHeader>
      <CardContent>
        <form onSubmit={onSubmit} className="max-w-sm space-y-4" noValidate>
          <FormError message={formError} />
          <FormField
            label="Current password"
            type="password"
            autoComplete="current-password"
            error={errors.currentPassword}
            {...register('currentPassword')}
          />
          <FormField
            label="New password"
            type="password"
            autoComplete="new-password"
            hint="8 to 128 characters"
            error={errors.newPassword}
            {...register('newPassword')}
          />
          <FormField
            label="Confirm new password"
            type="password"
            autoComplete="new-password"
            error={errors.confirmPassword}
            {...register('confirmPassword')}
          />
          <Button type="submit" disabled={isSubmitting}>
            {isSubmitting ? <Spinner /> : null} Change password
          </Button>
        </form>
      </CardContent>
    </Card>
  )
}

function SessionsCard() {
  const [logoutAll] = useMutation(LogoutAllMutation)
  const { logout } = useAuth()
  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-base">Active sessions</CardTitle>
        <CardDescription>
          The server doesn’t list individual sessions yet. You can sign out of every device at once.
        </CardDescription>
      </CardHeader>
      <CardContent>
        <ConfirmDialog
          trigger={<Button variant="outline">Sign out everywhere</Button>}
          title="Sign out of all devices?"
          description="Every session, including this one, will be signed out."
          confirmLabel="Sign out everywhere"
          destructive
          onConfirm={async () => {
            try {
              await logoutAll()
              await logout()
            } catch (error) {
              toast.error(errorMessage(error))
            }
          }}
        />
      </CardContent>
    </Card>
  )
}

const THEMES: { value: ThemePreference; label: string; icon: typeof Sun }[] = [
  { value: 'light', label: 'Light', icon: Sun },
  { value: 'dark', label: 'Dark', icon: Moon },
  { value: 'system', label: 'System', icon: Monitor },
]

function AppearanceCard() {
  const { theme, setTheme } = useTheme()
  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-base">Theme</CardTitle>
      </CardHeader>
      <CardContent>
        <div role="radiogroup" aria-label="Theme" className="grid max-w-md grid-cols-3 gap-2">
          {THEMES.map(({ value, label, icon: Icon }) => (
            <button
              key={value}
              type="button"
              role="radio"
              aria-checked={theme === value}
              onClick={() => setTheme(value)}
              className={cn(
                'flex flex-col items-center gap-2 rounded-lg border p-4 text-sm hover:bg-accent',
                theme === value && 'border-primary bg-accent',
              )}
            >
              <Icon className="size-5" /> {label}
            </button>
          ))}
        </div>
      </CardContent>
    </Card>
  )
}

export default function SettingsPage() {
  return (
    <div>
      <PageHeader title="Settings" />
      <Tabs defaultValue="security">
        <TabsList className="mb-4">
          <TabsTrigger value="security">Security</TabsTrigger>
          <TabsTrigger value="appearance">Appearance</TabsTrigger>
        </TabsList>
        <TabsContent value="security" className="space-y-4">
          <ChangePasswordCard />
          <SessionsCard />
        </TabsContent>
        <TabsContent value="appearance">
          <AppearanceCard />
        </TabsContent>
      </Tabs>
    </div>
  )
}
