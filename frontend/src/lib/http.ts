/** The one place that talks HTTP. Every failure leaves here as an ApiError. */

const BASE = (import.meta.env.VITE_API_BASE ?? '').replace(/\/$/, '');

export interface Detail {
  field: string;
  code: string;
  message: string;
}

export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    message: string,
    readonly details: Detail[] = [],
    readonly requestId = '',
    readonly retryAfter: number | null = null,
  ) {
    super(message);
    this.name = 'ApiError';
  }

  get isAuth() {
    return this.status === 401 || this.status === 403;
  }

  get isRateLimit() {
    return this.status === 429;
  }

  get isNetwork() {
    return this.status === 0;
  }
}

export interface Options {
  method?: 'GET' | 'POST' | 'PUT' | 'DELETE';
  body?: unknown;
  headers?: Record<string, string>;
  signal?: AbortSignal;
}

async function send(path: string, { method = 'GET', body, headers, signal }: Options): Promise<Response> {
  let response: Response;
  try {
    response = await fetch(BASE + path, {
      method,
      signal,
      headers: { ...(body === undefined ? {} : { 'Content-Type': 'application/json' }), ...headers },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch (e) {
    if (signal?.aborted) throw e;
    throw new ApiError(0, 'network.unreachable', 'The studio server does not answer. Is it still running?');
  }
  if (!response.ok) throw await failure(response);
  return response;
}

async function failure(response: Response): Promise<ApiError> {
  const text = await response.text();
  try {
    const { error } = JSON.parse(text);
    return new ApiError(
      response.status,
      error.code,
      error.message,
      error.details,
      error.request_id,
      error.retry_after,
    );
  } catch {
    // A proxy or a crash answers without the envelope.
    return new ApiError(response.status, 'http.error', `The server answered ${response.status}`);
  }
}

export async function request<T>(path: string, options: Options = {}): Promise<T> {
  const response = await send(path, options);
  return (response.status === 204 ? undefined : await response.json()) as T;
}

export async function requestBlob(path: string, options: Options = {}): Promise<Blob> {
  return (await send(path, options)).blob();
}

/** One line for a toast: the message, and the first detail when there is one. */
export function explain(error: unknown): string {
  if (error instanceof ApiError && error.details.length) {
    const { field, message } = error.details[0];
    const more = error.details.length > 1 ? ` (and ${error.details.length - 1} more)` : '';
    return `${field}: ${message}${more}`;
  }
  return error instanceof Error ? error.message : String(error);
}
