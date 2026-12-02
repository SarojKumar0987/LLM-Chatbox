import { Archive, ArchiveRestore, MoreHorizontal, Pencil, Pin, PinOff, Trash2 } from 'lucide-react'
import { memo, useState } from 'react'
import { NavLink } from 'react-router-dom'

import { ConfirmDialog } from '@/components/common/ConfirmDialog'
import { Button } from '@/components/ui/Button'
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/Dialog'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/DropdownMenu'
import { Input } from '@/components/ui/Input'
import { ROUTES } from '@/config/constants'
import { useConversationActions } from '@/features/conversations/hooks/useConversationActions'
import type { ConversationFieldsFragment } from '@/graphql/generated/graphql'
import { conversationTitle } from '@/features/chat/utils/chatItems'
import { cn } from '@/utils/cn'

function ConversationItemBase({
  conversation,
  onNavigate,
}: {
  conversation: ConversationFieldsFragment
  onNavigate?: () => void
}) {
  const actions = useConversationActions()
  const [renaming, setRenaming] = useState(false)
  const [deleting, setDeleting] = useState(false)
  const [title, setTitle] = useState(conversation.title ?? '')

  return (
    <li className="group relative">
      <NavLink
        to={ROUTES.chatConversation(conversation.id)}
        onClick={onNavigate}
        className={({ isActive }) =>
          cn(
            'block truncate rounded-md py-2 pr-8 pl-3 text-sm text-sidebar-foreground/90 hover:bg-sidebar-accent',
            isActive && 'bg-sidebar-accent font-medium text-sidebar-foreground',
          )
        }
      >
        {conversation.isPinned ? (
          <Pin className="mr-1 inline size-3 -rotate-45" aria-label="Pinned" />
        ) : null}
        {conversationTitle(conversation)}
      </NavLink>
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <Button
            variant="ghost"
            size="icon"
            className="absolute top-1/2 right-1 size-7 -translate-y-1/2 opacity-100 focus-visible:opacity-100 sm:opacity-0 sm:group-hover:opacity-100 data-[state=open]:opacity-100"
            aria-label={`Options for ${conversationTitle(conversation)}`}
          >
            <MoreHorizontal className="size-4" />
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="start">
          <DropdownMenuItem
            onSelect={() => {
              setTitle(conversation.title ?? '')
              setRenaming(true)
            }}
          >
            <Pencil /> Rename
          </DropdownMenuItem>
          <DropdownMenuItem
            onSelect={() => void actions.togglePin(conversation.id, conversation.isPinned)}
          >
            {conversation.isPinned ? <PinOff /> : <Pin />} {conversation.isPinned ? 'Unpin' : 'Pin'}
          </DropdownMenuItem>
          {conversation.isArchived ? (
            <DropdownMenuItem onSelect={() => void actions.unarchive(conversation.id)}>
              <ArchiveRestore /> Unarchive
            </DropdownMenuItem>
          ) : (
            <DropdownMenuItem onSelect={() => void actions.archive(conversation.id)}>
              <Archive /> Archive
            </DropdownMenuItem>
          )}
          <DropdownMenuSeparator />
          <DropdownMenuItem variant="destructive" onSelect={() => setDeleting(true)}>
            <Trash2 /> Delete
          </DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>

      <Dialog open={renaming} onOpenChange={setRenaming}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Rename conversation</DialogTitle>
          </DialogHeader>
          <form
            onSubmit={async (e) => {
              e.preventDefault()
              if (!title.trim()) return
              if (await actions.rename(conversation.id, title.trim())) setRenaming(false)
            }}
            className="space-y-4"
          >
            <Input
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              maxLength={255}
              autoFocus
              aria-label="Title"
            />
            <DialogFooter>
              <Button type="button" variant="ghost" onClick={() => setRenaming(false)}>
                Cancel
              </Button>
              <Button type="submit" disabled={!title.trim()}>
                Save
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      <ConfirmDialog
        open={deleting}
        onOpenChange={setDeleting}
        title="Delete conversation?"
        description={`"${conversationTitle(conversation)}" and its messages will be deleted.`}
        confirmLabel="Delete"
        destructive
        onConfirm={() => actions.remove(conversation.id)}
      />
    </li>
  )
}

export const ConversationItem = memo(ConversationItemBase)
