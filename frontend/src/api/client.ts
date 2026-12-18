import type { Mode, ModeState } from './types';

/** Header the backend requires on every kiosk REST call (openapi `kioskClient`; not a secret). */
export const KIOSK_HEADERS = { 'X-FC-Client': 'kiosk' } as const;

export class ApiError extends Error {
  readonly status: number;
  readonly code: string | null;

  constructor(status: number, code: string | null, message: string) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
  }
}

async function readProblem(response: Response): Promise<ApiError> {
  let code: string | null = null;
  let message = `HTTP ${String(response.status)}`;
  try {
    const body: unknown = await response.json();
    if (typeof body === 'object' && body !== null) {
      const record = body as Record<string, unknown>;
      if (typeof record['code'] === 'string') code = record['code'];
      if (typeof record['title'] === 'string') message = record['title'];
    }
  } catch {
    // Not a problem+json body; keep the status text.
  }
  return new ApiError(response.status, code, message);
}

async function request<T>(
  method: 'GET' | 'POST' | 'PUT',
  path: string,
  body?: unknown,
): Promise<T> {
  const headers: Record<string, string> = { ...KIOSK_HEADERS, Accept: 'application/json' };
  const init: RequestInit = { method, headers, credentials: 'same-origin' };
  if (body !== undefined) {
    headers['Content-Type'] = 'application/json';
    init.body = JSON.stringify(body);
  } else if (method !== 'GET') {
    headers['Content-Type'] = 'application/json';
  }
  const response = await fetch(`/api/v1${path}`, init);
  if (!response.ok) throw await readProblem(response);
  return (await response.json()) as T;
}

/** Typed wrappers for the mode operations (getMode, setMode, cycleMode, goHome). */
export const modeApi = {
  get: () => request<ModeState>('GET', '/mode'),
  set: (mode: Mode, reason: 'touch' | 'api' = 'touch') =>
    request<ModeState>('PUT', '/mode', { mode, reason }),
  cycle: () => request<ModeState>('POST', '/mode/cycle'),
  home: () => request<ModeState>('POST', '/mode/home'),
};
