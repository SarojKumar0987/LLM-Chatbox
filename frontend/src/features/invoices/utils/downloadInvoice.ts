import { toast } from 'sonner'

import { env } from '@/config/env'
import { getAccessToken } from '@/graphql/session'
import { downloadBlob } from '@/utils/csv'

export async function downloadInvoice(id: string, invoiceNumber: string): Promise<void> {
  try {
    const token = await getAccessToken()
    const response = await fetch(`${env.restUrl}/invoices/${encodeURIComponent(id)}/pdf`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    })
    if (!response.ok) throw new Error(`Download failed (${response.status})`)
    downloadBlob(await response.blob(), `${invoiceNumber}.pdf`)
  } catch (error) {
    toast.error(error instanceof Error ? error.message : 'Download failed')
  }
}
