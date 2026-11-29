interface JwtPayload {
  exp?: number
  [key: string]: unknown
}

export function isTokenExpired(token: string): boolean {
  try {
    const parts = token.split('.')
    if (parts.length !== 3) return true
    const payload = JSON.parse(atob(parts[1])) as JwtPayload
    if (typeof payload.exp !== 'number') return false
    return payload.exp < Date.now() / 1000
  } catch {
    return true // fail safe — unparseable token = treat as expired
  }
}
