import { Menu, PanelLeft, SquarePen } from 'lucide-react'
import { Link } from 'react-router-dom'

import { ThemeToggle } from '@/components/common/ThemeToggle'
import { Button } from '@/components/ui/button'
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip'
import { ROUTES } from '@/config/constants'
import { DocumentsMenu } from '@/features/chat/components/DocumentsMenu'
import { ModelSelector } from '@/features/chat/components/ModelSelector'
import type { DocumentFieldsFragment, ModelsQuery } from '@/graphql/generated/graphql'
import { NotificationBell } from '@/features/notifications/components/NotificationBell'
import { useUiStore } from '@/stores/uiStore'

interface ChatHeaderProps {
  conversationId: string | null
  title: string | null
  models: ModelsQuery['models']
  modelId: string | null
  onModelChange: (modelId: string) => void
  modelLocked?: boolean
  attachedDocuments: DocumentFieldsFragment[]
}

export function ChatHeader({
  conversationId,
  title,
  models,
  modelId,
  onModelChange,
  modelLocked,
  attachedDocuments,
}: ChatHeaderProps) {
  const collapsed = useUiStore((s) => s.sidebarCollapsed)
  const toggleSidebar = useUiStore((s) => s.toggleSidebar)
  const openMobile = useUiStore((s) => s.setMobileSidebarOpen)
  return (
    <header className="flex items-center gap-1 border-b px-2 py-1.5">
      <Button
        variant="ghost"
        size="icon"
        className="lg:hidden"
        onClick={() => openMobile(true)}
        aria-label="Open conversations"
      >
        <Menu />
      </Button>
      {collapsed ? (
        <>
          <Tooltip>
            <TooltipTrigger asChild>
              <Button
                variant="ghost"
                size="icon"
                className="hidden lg:inline-flex"
                onClick={toggleSidebar}
                aria-label="Show sidebar"
              >
                <PanelLeft />
              </Button>
            </TooltipTrigger>
            <TooltipContent>Show sidebar</TooltipContent>
          </Tooltip>
          <Button asChild variant="ghost" size="icon" className="hidden lg:inline-flex">
            <Link to={ROUTES.chat} aria-label="New chat">
              <SquarePen />
            </Link>
          </Button>
        </>
      ) : null}
      <ModelSelector
        models={models}
        value={modelId}
        onChange={onModelChange}
        disabled={modelLocked}
      />
      <h1 className="hidden min-w-0 flex-1 truncate text-center text-sm text-muted-foreground md:block">
        {title}
      </h1>
      <div className="ml-auto flex items-center gap-0.5">
        {conversationId ? (
          <DocumentsMenu conversationId={conversationId} attached={attachedDocuments} />
        ) : null}
        <NotificationBell />
        <ThemeToggle />
      </div>
    </header>
  )
}
