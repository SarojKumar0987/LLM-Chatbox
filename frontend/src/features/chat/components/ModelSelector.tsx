import { Check, ChevronDown, Lock } from 'lucide-react'
import { Link } from 'react-router-dom'

import { Button } from '@/components/ui/button'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuGroup,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { ROUTES } from '@/config/constants'
import type { ModelsQuery } from '@/graphql/generated/graphql'

type Model = ModelsQuery['models'][number]

const PROVIDER_NAMES: Record<string, string> = {
  openai: 'OpenAI',
  anthropic: 'Claude (Anthropic)',
  gemini: 'Gemini (Google)',
}

/** Models grouped by provider; ones outside the user's plan (or without a configured
 * provider key) are shown locked. */
export function ModelSelector({
  models,
  value,
  onChange,
  disabled,
}: {
  models: Model[]
  value: string | null
  onChange: (modelId: string) => void
  disabled?: boolean
}) {
  const current = models.find((m) => m.id === value)
  const providers = [...new Set(models.map((m) => m.provider))]
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button variant="ghost" className="gap-1 font-medium" disabled={disabled || !models.length}>
          {current?.displayName ?? 'Choose a model'}
          <ChevronDown className="size-4 opacity-60" />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="start" className="w-72">
        {providers.map((provider, i) => (
          <DropdownMenuGroup key={provider}>
            {i > 0 ? <DropdownMenuSeparator /> : null}
            <DropdownMenuLabel className="text-xs text-muted-foreground">
              {PROVIDER_NAMES[provider] ?? provider}
            </DropdownMenuLabel>
            {models
              .filter((m) => m.provider === provider)
              .map((m) => (
                <DropdownMenuItem
                  key={m.id}
                  disabled={!m.available}
                  onSelect={() => onChange(m.id)}
                  className="flex items-start gap-2"
                >
                  <div className="min-w-0 flex-1">
                    <p className="truncate">{m.displayName}</p>
                    <p className="text-xs text-muted-foreground">
                      {m.available
                        ? m.contextWindow
                          ? `${Math.round(m.contextWindow / 1000)}K context`
                          : m.name
                        : 'Not on your plan'}
                    </p>
                  </div>
                  {m.id === value ? (
                    <Check className="size-4" />
                  ) : !m.available ? (
                    <Lock className="size-3.5" />
                  ) : null}
                </DropdownMenuItem>
              ))}
          </DropdownMenuGroup>
        ))}
        {models.some((m) => !m.available) ? (
          <>
            <DropdownMenuSeparator />
            <DropdownMenuItem asChild>
              <Link to={ROUTES.pricing}>Upgrade for more models</Link>
            </DropdownMenuItem>
          </>
        ) : null}
      </DropdownMenuContent>
    </DropdownMenu>
  )
}
