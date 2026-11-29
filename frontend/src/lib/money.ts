const formatter = new Intl.NumberFormat('en', { maximumFractionDigits: 0 })

export function formatKobo(kobo: number): string {
  if (!Number.isInteger(kobo) || kobo < 0) {
    throw new Error(`formatKobo: expected non-negative integer, got ${kobo}`)
  }
  return `₦${formatter.format(Math.floor(kobo / 100))}`
}
