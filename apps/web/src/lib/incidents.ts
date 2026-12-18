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
  incident_category: string;
  severity: Severity;
  summary: string;
  probable_root_causes: ProbableRootCause[];
  diagnostic_steps: string[];
  recommended_actions: string[];
  missing_information: string[];
  escalation_required: boolean;
  uncertainty_notes: string[];
};

export type CompletedTriageState = {
  status: 'completed';
  provider: string;
  model: string;
  synthetic: boolean;
  reason: string | null;
  result: TriageResult;
};

export type IncompleteTriageState = {
  status: 'unavailable' | 'failed';
  provider: string;
  model: string | null;
  synthetic: boolean;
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
  raw_logs: string | null;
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
  raw_logs: string | null;
};

export type IncidentField =
  'title' | 'description' | 'category' | 'severity' | 'service' | 'environment' | 'raw_logs';

export type FieldErrors = Partial<Record<IncidentField, string>>;

export type IncidentFormValues = {
  title: string;
  description: string;
  category: string;
  severity: string;
  service: string;
  environment: string;
  raw_logs: string;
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

const MAX_SHORT_TEXT_LENGTH = 4000;
const ROOT_CAUSE_KEYS = ['cause', 'evidence', 'confidence'] as const;
const TRIAGE_RESULT_KEYS = [
  'incident_category',
  'severity',
  'summary',
  'probable_root_causes',
  'diagnostic_steps',
  'recommended_actions',
  'missing_information',
  'escalation_required',
  'uncertainty_notes',
] as const;
const TRIAGE_STATE_KEYS = ['status', 'provider', 'model', 'synthetic', 'reason', 'result'] as const;
const INCIDENT_KEYS = [
  'id',
  'title',
  'description',
  'category',
  'severity',
  'service',
  'environment',
  'raw_logs',
  'status',
  'created_at',
  'updated_at',
  'triage',
] as const;
const INCIDENT_LIST_KEYS = ['items', 'total'] as const;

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

export function isSeverity(value: unknown): value is Severity {
  return typeof value === 'string' && (SEVERITIES as readonly string[]).includes(value);
}

function isBoundedText(value: unknown, maxLength = MAX_SHORT_TEXT_LENGTH): value is string {
  if (typeof value !== 'string') {
    return false;
  }
  const length = value.trim().length;
  return length >= 1 && length <= maxLength;
}

function isNonEmptyString(value: unknown): value is string {
  return isBoundedText(value);
}

function isOptionalBoundedString(value: unknown, maxLength: number): value is string | null {
  return value === null || (typeof value === 'string' && value.length <= maxLength);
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

function parseTextList(value: unknown, maxItems = 50): string[] | null {
  if (!Array.isArray(value) || value.length < 1 || value.length > maxItems) {
    return null;
  }
  return parseArrayWith(value, (item) =>
    isBoundedText(item, MAX_SHORT_TEXT_LENGTH) ? item : null,
  );
}

function parseRootCause(value: unknown): ProbableRootCause | null {
  if (!isRecord(value) || !hasExactKeys(value, ROOT_CAUSE_KEYS)) {
    return null;
  }

  const { cause, evidence, confidence } = value;
  if (
    !isBoundedText(cause, MAX_SHORT_TEXT_LENGTH) ||
    !isBoundedText(evidence, MAX_SHORT_TEXT_LENGTH)
  ) {
    return null;
  }
  if (confidence !== 'LOW' && confidence !== 'MEDIUM' && confidence !== 'HIGH') {
    return null;
  }

  return { cause, evidence, confidence };
}

export function parseTriageResult(value: unknown): TriageResult | null {
  if (!isRecord(value) || !hasExactKeys(value, TRIAGE_RESULT_KEYS)) {
    return null;
  }

  const {
    incident_category: incidentCategory,
    severity,
    summary,
    escalation_required: escalationRequired,
  } = value;
  if (
    !isBoundedText(incidentCategory, MAX_SHORT_TEXT_LENGTH) ||
    !isSeverity(severity) ||
    !isBoundedText(summary, MAX_SHORT_TEXT_LENGTH) ||
    typeof escalationRequired !== 'boolean'
  ) {
    return null;
  }

  if (
    !Array.isArray(value.probable_root_causes) ||
    value.probable_root_causes.length < 1 ||
    value.probable_root_causes.length > 20
  ) {
    return null;
  }
  const probableRootCauses = parseArrayWith(value.probable_root_causes, parseRootCause);
  const diagnosticSteps = parseTextList(value.diagnostic_steps, 50);
  const recommendedActions = parseTextList(value.recommended_actions, 50);
  const missingInformation = parseTextList(value.missing_information, 50);
  const uncertaintyNotes = parseTextList(value.uncertainty_notes, 50);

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
    incident_category: incidentCategory,
    severity,
    summary,
    probable_root_causes: probableRootCauses,
    diagnostic_steps: diagnosticSteps,
    recommended_actions: recommendedActions,
    missing_information: missingInformation,
    escalation_required: escalationRequired,
    uncertainty_notes: uncertaintyNotes,
  };
}

export function parseTriageState(value: unknown): TriageState | null {
  if (!isRecord(value) || !hasExactKeys(value, TRIAGE_STATE_KEYS)) {
    return null;
  }

  const { status, provider, model, synthetic, reason, result } = value;
  if (status !== 'completed' && status !== 'unavailable' && status !== 'failed') {
    return null;
  }
  if (!isBoundedText(provider, MAX_SHORT_TEXT_LENGTH)) {
    return null;
  }
  if (!isOptionalBoundedString(model, 200)) {
    return null;
  }
  if (typeof synthetic !== 'boolean') {
    return null;
  }
  if (!isOptionalBoundedString(reason, 500)) {
    return null;
  }

  if (status === 'completed') {
    if (!model) {
      return null;
    }
    const parsedResult = parseTriageResult(result);
    if (!parsedResult) {
      return null;
    }
    return { status, provider, model, synthetic, reason, result: parsedResult };
  }

  if (result !== null) {
    return null;
  }
  return { status, provider, model, synthetic, reason, result: null };
}

export function parseIncident(value: unknown): Incident | null {
  if (!isRecord(value) || !hasExactKeys(value, INCIDENT_KEYS)) {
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
    raw_logs: rawLogs,
    status,
    created_at: createdAt,
    updated_at: updatedAt,
    triage,
  } = value;

  if (
    !isBoundedText(id, 64) ||
    !isBoundedText(title, 160) ||
    !isBoundedText(description, 10000) ||
    !isBoundedText(category, 100) ||
    !isSeverity(severity) ||
    status !== 'open' ||
    !isTimestamp(createdAt) ||
    !isTimestamp(updatedAt)
  ) {
    return null;
  }
  if (!isOptionalBoundedString(service, 120)) {
    return null;
  }
  if (!isOptionalBoundedString(environment, 120)) {
    return null;
  }
  if (!isOptionalBoundedString(rawLogs, 20000)) {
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
    raw_logs: rawLogs,
    status,
    created_at: createdAt,
    updated_at: updatedAt,
    triage: parsedTriage,
  };
}

export function parseIncidentListPayload(value: unknown): IncidentListPayload | null {
  if (!isRecord(value) || !hasExactKeys(value, INCIDENT_LIST_KEYS)) {
    return null;
  }
  if (!Array.isArray(value.items)) {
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
  const rawLogs = values.raw_logs.trim();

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

  if (rawLogs.length > 20000) {
    errors.raw_logs = 'Keep the raw logs to 20,000 characters or fewer.';
  }

  return errors;
}

export function toIncidentPayload(values: IncidentFormValues): IncidentCreateInput | null {
  if (Object.keys(validateIncidentForm(values)).length > 0 || !isSeverity(values.severity)) {
    return null;
  }

  const service = values.service.trim();
  const environment = values.environment.trim();
  const rawLogs = values.raw_logs.trim();

  return {
    title: values.title.trim(),
    description: values.description.trim(),
    category: values.category.trim(),
    severity: values.severity,
    service: service || null,
    environment: environment || null,
    raw_logs: rawLogs || null,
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
    value === 'environment' ||
    value === 'raw_logs'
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

export async function retriageIncident(
  baseUrl: string,
  incidentId: string,
  options: IncidentRequestOptions = {},
): Promise<IncidentResult> {
  const result = await requestJson(
    `${incidentsUrl(baseUrl)}/${encodeURIComponent(incidentId)}/triage`,
    {
      method: 'POST',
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
