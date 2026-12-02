/** Client-side CSV export of data already loaded in a table (the backend has no report
 * export operation besides documentsCsv). Cells starting with = + - @ are prefixed with
 * a quote so spreadsheets don't run them as formulas. */
const BOM = String.fromCharCode(0xfeff)

type Cell = string | number | boolean | null | undefined

function escapeCell(value: Cell): string {
  if (value === null || value === undefined) return ''
  let text = String(value)
  if (/^[=+\-@\t\r]/.test(text)) text = `'${text}`
  return /[",\n\r]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text
}

export function toCsv(headers: string[], rows: Cell[][]): string {
  return [headers, ...rows].map((row) => row.map(escapeCell).join(',')).join('\r\n')
}

export function downloadBlob(blob: Blob, fileName: string): void {
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = fileName
  link.rel = 'noopener'
  document.body.appendChild(link)
  link.click()
  link.remove()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

export function downloadCsv(fileName: string, headers: string[], rows: Cell[][]): void {
  downloadBlob(new Blob([BOM + toCsv(headers, rows)], { type: 'text/csv;charset=utf-8' }), fileName)
}
