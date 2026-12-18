export type ModelStatus = {
  available: boolean;
  provider: string;
  model: string | null;
  synthetic: boolean;
  reason: string | null;
};

export type ModelStatusErrorReason = 'network' | 'api' | 'unexpected_response' | 'configuration';

export type ModelStatusResult =
  | { state: 'loaded'; status: ModelStatus; requestId: string | null }
  | { state: 'error'; reason: ModelStatusErrorReason; requestId: string | null };

export type ModelStatusRequestOptions = {
  fetchImpl?: typeof fetch;
  signal?: AbortSignal;
};

const MODEL_STATUS_KEYS = ['available', 'provider', 'model', 'synthetic', 'reason'] as const;

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

function hasExactKeys(value: Record<string, unknown>, keys: readonly string[]): boolean {
  const actualKeys = Object.keys(value);
  return (
    actualKeys.length === keys.length &&
    keys.every((key) => Object.prototype.hasOwnProperty.call(value, key))
  );
}

export function parseModelStatusPayload(value: unknown): ModelStatus | null {
  if (!isRecord(value) || !hasExactKeys(value, MODEL_STATUS_KEYS)) {
    return null;
  }

  const { available, provider, model, synthetic, reason } = value;

  if (typeof available !== 'boolean') {
    return null;
  }
  if (
    typeof provider !== 'string' ||
    provider.trim().length === 0 ||
    provider.trim().length > 100
  ) {
    return null;
  }
  if (model !== null && (typeof model !== 'string' || model.length > 200)) {
    return null;
  }
  if (typeof synthetic !== 'boolean') {
    return null;
  }
  if (reason !== null && (typeof reason !== 'string' || reason.length > 500)) {
    return null;
  }

  return { available, provider, model, synthetic, reason };
}

function errorRequestId(body: unknown): string | null {
  if (!isRecord(body) || !isRecord(body.error)) {
    return null;
  }
  return typeof body.error.request_id === 'string' ? body.error.request_id : null;
}

export async function fetchModelStatus(
  baseUrl: string,
  options: ModelStatusRequestOptions = {},
): Promise<ModelStatusResult> {
  const fetchImpl = options.fetchImpl ?? fetch;
  const requestUrl = `${baseUrl.replace(/\/$/, '')}/api/v1/model/status`;

  let response: Response;
  try {
    response = await fetchImpl(requestUrl, {
      method: 'GET',
      headers: { Accept: 'application/json' },
      cache: 'no-store',
      signal: options.signal,
    });
  } catch (error) {
    if (error instanceof Error && error.name === 'AbortError') {
      throw error;
    }
    return { state: 'error', requestId: null, reason: 'network' };
  }

  let body: unknown = null;
  try {
    body = await response.json();
  } catch {
    body = null;
  }

  const requestId = response.headers.get('x-request-id') ?? errorRequestId(body);
  if (!response.ok) {
    return { state: 'error', requestId, reason: 'api' };
  }

  const status = parseModelStatusPayload(body);
  if (!status) {
    return { state: 'error', requestId, reason: 'unexpected_response' };
  }
  return { state: 'loaded', status, requestId };
}
