import { useAuthStore } from '@/stores/authStore'

const BASE_URL = import.meta.env.VITE_API_URL

// ─── Error types ─────────────────────────────────────────────────────────────

export class OfflineError extends Error {
  constructor() {
    super('No network connection')
    this.name = 'OfflineError'
  }
}

export class ApiError extends Error {
  constructor(
    public readonly status: number,
    message: string,
    public readonly data?: unknown
  ) {
    super(message)
    this.name = 'ApiError'
  }
}

// ─── Token refresh (shared across concurrent 401s) ────────────────────────────

let refreshPromise: Promise<string | null> | null = null

async function executeRefresh(): Promise<string | null> {
  const { refreshToken, setAccessToken, clearAuth } = useAuthStore.getState()

  if (!refreshToken) {
    clearAuth()
    return null
  }

  try {
    const res = await fetch(`${BASE_URL}/auth/refresh`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ refresh_token: refreshToken }),
    })

    if (!res.ok) {
      clearAuth()
      return null
    }

    const json = (await res.json()) as { access_token: string }
    setAccessToken(json.access_token)
    return json.access_token
  } catch {
    clearAuth()
    return null
  }
}

function getRefreshPromise(): Promise<string | null> {
  if (!refreshPromise) {
    refreshPromise = executeRefresh().finally(() => {
      refreshPromise = null
    })
  }
  return refreshPromise
}

// ─── Core fetch wrapper ───────────────────────────────────────────────────────

type Method = 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE'

async function uploadRequest<T>(path: string, formData: FormData, signal?: AbortSignal): Promise<T> {
  if (!navigator.onLine) throw new OfflineError()

  const url = `${BASE_URL}${path}`
  const { accessToken } = useAuthStore.getState()

  const makeHeaders = (token: string | null) => {
    const h: Record<string, string> = {}
    if (token) h['Authorization'] = `Bearer ${token}`
    return h
  }

  const res = await fetch(url, { method: 'POST', headers: makeHeaders(accessToken), body: formData, signal })

  if (res.status === 401) {
    const newToken = await getRefreshPromise()
    if (!newToken) throw new ApiError(401, 'Session expired')
    const retryRes = await fetch(url, { method: 'POST', headers: makeHeaders(newToken), body: formData, signal })
    if (!retryRes.ok) {
      const errorData = await retryRes.json().catch(() => null)
      throw new ApiError(retryRes.status, `HTTP ${retryRes.status}`, errorData)
    }
    return parseResponse<T>(retryRes)
  }

  if (!res.ok) {
    const errorData = await res.json().catch(() => null)
    throw new ApiError(res.status, `HTTP ${res.status}`, errorData)
  }

  return parseResponse<T>(res)
}

interface RequestOptions {
  method?: Method
  body?: unknown
  skipAuth?: boolean
  signal?: AbortSignal
}

function buildHeaders(token: string | null, skipAuth: boolean): Record<string, string> {
  const headers: Record<string, string> = { 'Content-Type': 'application/json' }
  if (!skipAuth && token) headers['Authorization'] = `Bearer ${token}`
  return headers
}

async function doFetch(url: string, method: Method, headers: Record<string, string>, body: unknown, signal?: AbortSignal): Promise<Response> {
  return fetch(url, {
    method,
    headers,
    signal,
    body: body !== undefined ? JSON.stringify(body) : undefined,
  })
}

async function parseResponse<T>(res: Response): Promise<T> {
  if (res.status === 204) return undefined as T

  const text = await res.text()
  if (!text) return undefined as T

  try {
    return JSON.parse(text) as T
  } catch {
    throw new ApiError(res.status, 'Invalid JSON response')
  }
}

async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  if (!navigator.onLine) throw new OfflineError()

  const { method = 'GET', body, skipAuth = false, signal } = options
  const url = `${BASE_URL}${path}`
  const { accessToken } = useAuthStore.getState()

  const res = await doFetch(url, method, buildHeaders(accessToken, skipAuth), body, signal)

  // ── 401: refresh and retry once ──────────────────────────────────────────
  if (res.status === 401 && !skipAuth) {
    const newToken = await getRefreshPromise()

    if (!newToken) throw new ApiError(401, 'Session expired')

    const retryRes = await doFetch(url, method, buildHeaders(newToken, false), body, signal)

    if (!retryRes.ok) {
      const errorData = await retryRes.json().catch(() => null)
      throw new ApiError(retryRes.status, `HTTP ${retryRes.status}`, errorData)
    }

    return parseResponse<T>(retryRes)
  }

  if (!res.ok) {
    const errorData = await res.json().catch(() => null)
    throw new ApiError(res.status, `HTTP ${res.status}`, errorData)
  }

  return parseResponse<T>(res)
}

// ─── Public API ───────────────────────────────────────────────────────────────

export const api = {
  get: <T>(path: string, signal?: AbortSignal) =>
    request<T>(path, { method: 'GET', signal }),

  post: <T>(path: string, body?: unknown, signal?: AbortSignal) =>
    request<T>(path, { method: 'POST', body, signal }),

  put: <T>(path: string, body?: unknown, signal?: AbortSignal) =>
    request<T>(path, { method: 'PUT', body, signal }),

  patch: <T>(path: string, body?: unknown, signal?: AbortSignal) =>
    request<T>(path, { method: 'PATCH', body, signal }),

  delete: <T>(path: string, signal?: AbortSignal) =>
    request<T>(path, { method: 'DELETE', signal }),

  // For token refresh, registration, and invite validation — no auth header
  public: {
    get: <T>(path: string) =>
      request<T>(path, { method: 'GET', skipAuth: true }),
    post: <T>(path: string, body?: unknown) =>
      request<T>(path, { method: 'POST', body, skipAuth: true }),
  },

  // For multipart file uploads (Content-Type set by browser for correct boundary)
  upload: <T>(path: string, formData: FormData, signal?: AbortSignal) =>
    uploadRequest<T>(path, formData, signal),
}
