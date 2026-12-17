export const SEVERITIES = ['LOW', 'MEDIUM', 'HIGH', 'CRITICAL', 'UNKNOWN'] as const;

export type Severity = (typeof SEVERITIES)[number];

export type IncidentStatus = 'open';

export type Confidence = 'LOW' | 'MEDIUM' | 'HIGH';

export type ProbableRootCause = {
  cause: string;
  evidence: string;
  confidence: Confidence;
};

export type TriageResult = {
  probable_root_causes: ProbableRootCause[];
  diagnostic_steps: string[];
  recommended_actions: string[];
  missing_information: string[];
  uncertainty_notes: string[];
};

export type CompletedTriageState = {
  status: 'completed';
  provider: string;
  model: string;
  reason: string | null;
  result: TriageResult;
};

export type IncompleteTriageState = {
  status: 'unavailable' | 'failed';
  provider: string;
  model: string | null;
  reason: string | null;
  result: null;
};

export type TriageState = CompletedTriageState | IncompleteTriageState;

export type Incident = {
  id: string;
  title: string;
  description: string;
  category: string;
  severity: Severity;
  service: string | null;
  environment: string | null;
  status: IncidentStatus;
  created_at: string;
  updated_at: string;
  triage: TriageState;
};

export type IncidentListPayload = {
  items: Incident[];
  total: number;
};

export type IncidentCreateInput = {
  title: string;
  description: string;
  category: string;
  severity: Severity;
  service: string | null;
  environment: string | null;
};

export type IncidentField =
  'title' | 'description' | 'category' | 'severity' | 'service' | 'environment';

export type FieldErrors = Partial<Record<IncidentField, string>>;

export type IncidentFormValues = {
  title: string;
  description: string;
  category: string;
  severity: string;
  service: string;
  environment: string;
};

export type IncidentFailureKind =
  | 'network'
  | 'not_found'
  | 'validation'
  | 'unavailable'
  | 'server'
  | 'unexpected_response'
  | 'configuration';

export type IncidentFailure = {
  ok: false;
  kind: IncidentFailureKind;
  message: string;
  requestId: string | null;
  fieldErrors: FieldErrors;
};

export type IncidentResult = { ok: true; incident: Incident } | IncidentFailure;

export type IncidentListResult = { ok: true; items: Incident[]; total: number } | IncidentFailure;

export type IncidentRequestOptions = {
  fetchImpl?: typeof fetch;
  signal?: AbortSignal;
};

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

export function isSeverity(value: unknown): value is Severity {
  return typeof value === 'string' && (SEVERITIES as readonly string[]).includes(value);
}

function isNonEmptyString(value: unknown): value is string {
  return typeof value === 'string' && value.trim().length > 0;
}

function isTimestamp(value: unknown): value is string {
  return isNonEmptyString(value) && !Number.isNaN(Date.parse(value));
}

function parseArrayWith<T>(value: unknown, parser: (item: unknown) => T | null): T[] | null {
  if (!Array.isArray(value)) {
    return null;
  }

  const parsedItems: T[] = [];
  for (const item of value) {
    const parsed = parser(item);
    if (parsed === null) {
      return null;
    }
    parsedItems.push(parsed);
  }
  return parsedItems;
}

function parseTextList(value: unknown): string[] | null {
  return parseArrayWith(value, (item) => (isNonEmptyString(item) ? item : null));
}

function parseRootCause(value: unknown): ProbableRootCause | null {
  if (!isRecord(value)) {
    return null;
  }

  const { cause, evidence, confidence } = value;
  if (!isNonEmptyString(cause) || !isNonEmptyString(evidence)) {
    return null;
  }
  if (confidence !== 'LOW' && confidence !== 'MEDIUM' && confidence !== 'HIGH') {
    return null;
  }

  return { cause, evidence, confidence };
}

export function parseTriageResult(value: unknown): TriageResult | null {
  if (!isRecord(value)) {
    return null;
  }

  const probableRootCauses = parseArrayWith(value.probable_root_causes, parseRootCause);
  const diagnosticSteps = parseTextList(value.diagnostic_steps);
  const recommendedActions = parseTextList(value.recommended_actions);
  const missingInformation = parseTextList(value.missing_information);
  const uncertaintyNotes = parseTextList(value.uncertainty_notes);

  if (
    !probableRootCauses ||
    !diagnosticSteps ||
    !recommendedActions ||
    !missingInformation ||
    !uncertaintyNotes
  ) {
    return null;
  }

  return {
    probable_root_causes: probableRootCauses,
    diagnostic_steps: diagnosticSteps,
    recommended_actions: recommendedActions,
    missing_information: missingInformation,
    uncertainty_notes: uncertaintyNotes,
  };
}

export function parseTriageState(value: unknown): TriageState | null {
  if (!isRecord(value)) {
    return null;
  }

  const { status, provider, model, reason, result } = value;
  if (status !== 'completed' && status !== 'unavailable' && status !== 'failed') {
    return null;
  }
  if (!isNonEmptyString(provider)) {
    return null;
  }
  if (model !== null && typeof model !== 'string') {
    return null;
  }
  if (reason !== null && typeof reason !== 'string') {
    return null;
  }

  if (status === 'completed') {
    if (!isNonEmptyString(model)) {
      return null;
    }
    const parsedResult = parseTriageResult(result);
    if (!parsedResult) {
      return null;
    }
    return { status, provider, model, reason, result: parsedResult };
  }

  if (result !== null) {
    return null;
  }
  return { status, provider, model, reason, result: null };
}

export function parseIncident(value: unknown): Incident | null {
  if (!isRecord(value)) {
    return null;
  }

  const {
    id,
    title,
    description,
    category,
    severity,
    service,
    environment,
    status,
    created_at: createdAt,
    updated_at: updatedAt,
    triage,
  } = value;

  if (
    !isNonEmptyString(id) ||
    !isNonEmptyString(title) ||
    !isNonEmptyString(description) ||
    !isNonEmptyString(category) ||
    !isSeverity(severity) ||
    status !== 'open' ||
    !isTimestamp(createdAt) ||
    !isTimestamp(updatedAt)
  ) {
    return null;
  }
  if (service !== null && typeof service !== 'string') {
    return null;
  }
  if (environment !== null && typeof environment !== 'string') {
    return null;
  }

  const parsedTriage = parseTriageState(triage);
  if (!parsedTriage) {
    return null;
  }

  return {
    id,
    title,
    description,
    category,
    severity,
    service,
    environment,
    status,
    created_at: createdAt,
    updated_at: updatedAt,
    triage: parsedTriage,
  };
}

export function parseIncidentListPayload(value: unknown): IncidentListPayload | null {
  if (!isRecord(value) || !Array.isArray(value.items)) {
    return null;
  }
  if (typeof value.total !== 'number' || !Number.isInteger(value.total) || value.total < 0) {
    return null;
  }

  const items = parseArrayWith(value.items, parseIncident);
  if (!items) {
    return null;
  }

  return { items, total: value.total };
}

export function validateIncidentForm(values: IncidentFormValues): FieldErrors {
  const errors: FieldErrors = {};
  const title = values.title.trim();
  const description = values.description.trim();
  const category = values.category.trim();
  const service = values.service.trim();
  const environment = values.environment.trim();

  if (!title) {
    errors.title = 'Enter an incident title.';
  } else if (title.length < 3) {
    errors.title = 'Use at least 3 characters for the title.';
  } else if (title.length > 160) {
    errors.title = 'Keep the title to 160 characters or fewer.';
  }

  if (!description) {
    errors.description = 'Describe what happened and what evidence is available.';
  } else if (description.length < 10) {
    errors.description = 'Use at least 10 characters for the description.';
  } else if (description.length > 10000) {
    errors.description = 'Keep the description to 10,000 characters or fewer.';
  }

  if (!category) {
    errors.category = 'Enter an incident category.';
  } else if (category.length < 2) {
    errors.category = 'Use at least 2 characters for the category.';
  } else if (category.length > 100) {
    errors.category = 'Keep the category to 100 characters or fewer.';
  }

  if (!isSeverity(values.severity)) {
    errors.severity = 'Choose a valid severity.';
  }

  if (service.length > 120) {
    errors.service = 'Keep the service name to 120 characters or fewer.';
  }

  if (environment.length > 120) {
    errors.environment = 'Keep the environment to 120 characters or fewer.';
  }

  return errors;
}

export function toIncidentPayload(values: IncidentFormValues): IncidentCreateInput | null {
  if (Object.keys(validateIncidentForm(values)).length > 0 || !isSeverity(values.severity)) {
    return null;
  }

  const service = values.service.trim();
  const environment = values.environment.trim();

  return {
    title: values.title.trim(),
    description: values.description.trim(),
    category: values.category.trim(),
    severity: values.severity,
    service: service || null,
    environment: environment || null,
  };
}

export function formatIncidentTimestamp(value: string): string {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) {
    return value;
  }

  const formatter = new Intl.DateTimeFormat('en', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    hourCycle: 'h23',
    timeZone: 'UTC',
  });
  return `${formatter.format(date)} UTC`;
}

export function configurationFailure(): IncidentFailure {
  return makeFailure(
    'configuration',
    'The API URL is not configured correctly. Check NEXT_PUBLIC_API_BASE_URL.',
    null,
  );
}

function makeFailure(
  kind: IncidentFailureKind,
  message: string,
  requestId: string | null,
  fieldErrors: FieldErrors = {},
): IncidentFailure {
  return { ok: false, kind, message, requestId, fieldErrors };
}

function getErrorDetails(body: unknown): { details: unknown; requestId: string | null } {
  if (!isRecord(body) || !isRecord(body.error)) {
    return { details: null, requestId: null };
  }

  const requestId = typeof body.error.request_id === 'string' ? body.error.request_id : null;
  return { details: body.error.details, requestId };
}

function isIncidentField(value: string): value is IncidentField {
  return (
    value === 'title' ||
    value === 'description' ||
    value === 'category' ||
    value === 'severity' ||
    value === 'service' ||
    value === 'environment'
  );
}

function parseFieldErrors(details: unknown): FieldErrors {
  if (!Array.isArray(details)) {
    return {};
  }

  const fieldErrors: FieldErrors = {};
  for (const detail of details) {
    if (!isRecord(detail) || !Array.isArray(detail.location)) {
      continue;
    }
    const field = detail.location.at(-1);
    const message = detail.message;
    if (
      typeof field === 'string' &&
      isIncidentField(field) &&
      typeof message === 'string' &&
      fieldErrors[field] === undefined
    ) {
      fieldErrors[field] = message;
    }
  }
  return fieldErrors;
}

function failureFromResponse(
  response: Response,
  body: unknown,
  requestId: string | null,
): IncidentFailure {
  if (response.status === 404) {
    return makeFailure('not_found', 'This incident could not be found.', requestId);
  }
  if (response.status === 422) {
    const { details } = getErrorDetails(body);
    return makeFailure(
      'validation',
      'Check the highlighted fields and try again.',
      requestId,
      parseFieldErrors(details),
    );
  }
  if (response.status === 503) {
    return makeFailure(
      'unavailable',
      'The incident service is temporarily unavailable. Please try again.',
      requestId,
    );
  }
  if (response.status >= 500) {
    return makeFailure(
      'server',
      'The incident service returned an error. Please try again.',
      requestId,
    );
  }
  return makeFailure(
    'unexpected_response',
    'The incident request could not be completed.',
    requestId,
  );
}

type JsonExchange = {
  response: Response;
  body: unknown;
  requestId: string | null;
};

async function requestJson(
  requestUrl: string,
  init: RequestInit,
  options: IncidentRequestOptions,
): Promise<{ ok: true; exchange: JsonExchange } | { ok: false; failure: IncidentFailure }> {
  const fetchImpl = options.fetchImpl ?? fetch;

  let response: Response;
  try {
    response = await fetchImpl(requestUrl, { ...init, signal: options.signal });
  } catch (error) {
    if (error instanceof Error && error.name === 'AbortError') {
      throw error;
    }
    return {
      ok: false,
      failure: makeFailure(
        'network',
        'Could not reach the IntegrAI API. Check that it is running and try again.',
        null,
      ),
    };
  }

  let body: unknown = null;
  try {
    body = await response.json();
  } catch {
    body = null;
  }

  const headerRequestId = response.headers.get('x-request-id');
  const { requestId: bodyRequestId } = getErrorDetails(body);
  return {
    ok: true,
    exchange: { response, body, requestId: headerRequestId ?? bodyRequestId },
  };
}

function incidentsUrl(baseUrl: string): string {
  return `${baseUrl.replace(/\/$/, '')}/api/v1/incidents`;
}

export async function fetchIncidents(
  baseUrl: string,
  options: IncidentRequestOptions = {},
): Promise<IncidentListResult> {
  const result = await requestJson(
    incidentsUrl(baseUrl),
    {
      method: 'GET',
      headers: { Accept: 'application/json' },
      cache: 'no-store',
    },
    options,
  );
  if (!result.ok) {
    return result.failure;
  }

  const { response, body, requestId } = result.exchange;
  if (!response.ok) {
    return failureFromResponse(response, body, requestId);
  }

  const payload = parseIncidentListPayload(body);
  if (!payload) {
    return makeFailure(
      'unexpected_response',
      'The API returned an unexpected incidents payload.',
      requestId,
    );
  }
  return { ok: true, items: payload.items, total: payload.total };
}

export async function fetchIncident(
  baseUrl: string,
  incidentId: string,
  options: IncidentRequestOptions = {},
): Promise<IncidentResult> {
  const result = await requestJson(
    `${incidentsUrl(baseUrl)}/${encodeURIComponent(incidentId)}`,
    {
      method: 'GET',
      headers: { Accept: 'application/json' },
      cache: 'no-store',
    },
    options,
  );
  if (!result.ok) {
    return result.failure;
  }

  const { response, body, requestId } = result.exchange;
  if (!response.ok) {
    return failureFromResponse(response, body, requestId);
  }

  const incident = parseIncident(body);
  if (!incident) {
    return makeFailure(
      'unexpected_response',
      'The API returned an unexpected incident payload.',
      requestId,
    );
  }
  return { ok: true, incident };
}

export async function createIncident(
  baseUrl: string,
  input: IncidentCreateInput,
  options: IncidentRequestOptions = {},
): Promise<IncidentResult> {
  const result = await requestJson(
    incidentsUrl(baseUrl),
    {
      method: 'POST',
      headers: { Accept: 'application/json', 'Content-Type': 'application/json' },
      body: JSON.stringify(input),
      cache: 'no-store',
    },
    options,
  );
  if (!result.ok) {
    return result.failure;
  }

  const { response, body, requestId } = result.exchange;
  if (!response.ok) {
    return failureFromResponse(response, body, requestId);
  }

  const incident = parseIncident(body);
  if (!incident) {
    return makeFailure(
      'unexpected_response',
      'The API returned an unexpected incident payload.',
      requestId,
    );
  }
  return { ok: true, incident };
}
