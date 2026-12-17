export type ReadinessPayload = {
  status: 'ready' | 'not_ready';
  checks: {
    mongodb: 'ok' | 'unavailable';
  };
};

export type ReadinessResult =
  | { state: 'ready'; requestId: string | null }
  | { state: 'degraded'; requestId: string | null }
  | {
      state: 'unavailable';
      requestId: string | null;
      reason: 'network' | 'unexpected_response' | 'configuration';
    };

export type ReadinessRequestOptions = {
  fetchImpl?: typeof fetch;
  signal?: AbortSignal;
};

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null;
}

export function parseReadinessPayload(value: unknown): ReadinessPayload | null {
  if (!isRecord(value) || !isRecord(value.checks)) {
    return null;
  }

  const { status } = value;
  const { mongodb } = value.checks;

  if (status !== 'ready' && status !== 'not_ready') {
    return null;
  }
  if (mongodb !== 'ok' && mongodb !== 'unavailable') {
    return null;
  }

  return { status, checks: { mongodb } };
}

export async function fetchReadiness(
  baseUrl: string,
  options: ReadinessRequestOptions = {},
): Promise<ReadinessResult> {
  const fetchImpl = options.fetchImpl ?? fetch;
  const requestUrl = `${baseUrl.replace(/\/$/, '')}/health/ready`;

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
    return { state: 'unavailable', requestId: null, reason: 'network' };
  }

  const requestId = response.headers.get('x-request-id');
  let body: unknown = null;
  try {
    body = await response.json();
  } catch {
    body = null;
  }

  const payload = parseReadinessPayload(body);
  if (!payload) {
    return { state: 'unavailable', requestId, reason: 'unexpected_response' };
  }

  if (response.ok && payload.status === 'ready' && payload.checks.mongodb === 'ok') {
    return { state: 'ready', requestId };
  }

  if (payload.status === 'not_ready' || payload.checks.mongodb === 'unavailable') {
    return { state: 'degraded', requestId };
  }

  return { state: 'unavailable', requestId, reason: 'unexpected_response' };
}
