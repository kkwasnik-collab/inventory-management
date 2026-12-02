// CSV export helpers

// Spreadsheet apps run a cell as a formula when a text value starts with one of these characters.
// Prefixing a single quote keeps imported inventory data (names, locations) from executing as a formula.
const FORMULA_START = /^[=+\-@\t\r]/

function escapeCell(value) {
  if (value === null || value === undefined) return ''
  let text = String(value)
  // Only text is guarded; real numbers (including negative ones) stay as-is so spreadsheets keep them numeric
  if (typeof value !== 'number' && FORMULA_START.test(text)) text = `'${text}`
  // Quote cells that contain a delimiter, quote or line break; double any quotes inside
  if (/[",\r\n]/.test(text)) text = `"${text.replace(/"/g, '""')}"`
  return text
}

/**
 * Build CSV text from a header row and data rows (arrays of cell values).
 * Lines end with CRLF as RFC 4180 specifies.
 */
export function toCsv(headers, rows) {
  return [headers, ...rows].map((row) => row.map(escapeCell).join(',')).join('\r\n')
}

/**
 * Download CSV text as a file in the browser.
 * A UTF-8 byte order mark is added so Excel reads accented and Japanese text correctly.
 */
export function downloadCsv(filename, csvText) {
  const blob = new Blob(['\uFEFF', csvText], { type: 'text/csv;charset=utf-8;' })
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  document.body.appendChild(link)
  link.click()
  document.body.removeChild(link)
  // Release the blob later: Safari and some Firefox versions read it asynchronously, so revoking
  // immediately can cancel the download
  setTimeout(() => URL.revokeObjectURL(url), 10000)
}
