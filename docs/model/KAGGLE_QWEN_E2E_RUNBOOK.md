# Temporary Kaggle Qwen End-to-End Verification Runbook

> **Status: verified end-to-end on 2026-12-18 for one incident.** The live run used the unchanged
> adapter in a Kaggle GPU session exposed through a temporary authenticated HTTPS Pinggy tunnel;
> the local Docker API reported live `qwen` status, stored the incident and persisted and displayed
> a completed nine-field triage. See [Verified run record](#verified-run-record-2026-12-18).
> Mocked tests are not real inference or evaluation evidence, and this single run is integration
> evidence only: accuracy, quality, production availability and evaluation remain unestablished.
> Do not update evaluation reports or accuracy claims from it.

## Fixed identity and contract

- Base model: `Qwen/Qwen3.5-2B`
- Base-model revision: `15852e8c16360a2fea060d615a32b45270f8a8fc`
- Adapter: unchanged existing LoRA adapter; do not modify or retrain it. The verified run reported
  adapter identifier `mugeshbabu/integrai-incident-intelligence`, configured via
  `INTEGRAI_QWEN_EXPECTED_ADAPTER` and validated against `/predict` metadata.
- Never load the model locally on the Mac, never use paid services, and never commit secrets or
  tunnel URLs.

The notebook endpoint must be bearer-protected and implement:

- `GET /health` → HTTP 200 JSON object with `"status": "ok"` (extra health fields are tolerated).
- `POST /predict` → request JSON with exactly `title`, `description`, `category`, `severity`,
  `service`, `environment`, `raw_logs`; response JSON with exactly:
  - `raw_output`: exact decoded model output string;
  - `metadata`: exactly `model`, `model_revision`, `adapter`, `hit_max_new_tokens`.
  Metadata must match the configured values and `hit_max_new_tokens` must be `false`.

The backend accepts only raw JSON or one surrounding JSON Markdown fence and validates the exact
nine-field `TriageResult`; invalid, truncated, prose-wrapped, duplicate-key, non-finite or
metadata-mismatched responses become honest `failed`/`unavailable` triage states with
`result: null` and never fall back to mock output.

## Verified run record (2026-12-18)

| Item | Verified result |
| --- | --- |
| Model / revision | `Qwen/Qwen3.5-2B` / `15852e8c16360a2fea060d615a32b45270f8a8fc` |
| Adapter | `mugeshbabu/integrai-incident-intelligence` |
| Hosting | Kaggle GPU notebook; bearer-protected `/health` and `/predict`; temporary authenticated HTTPS Pinggy tunnel (URL and bearer key local-only, not recorded) |
| Local runtime | Docker Compose FastAPI API connected to the remote inference service |
| `GET /api/v1/model/status` | `available: true`, `provider: "qwen"`, `model: "Qwen/Qwen3.5-2B"`, `synthetic: false`, `reason: null` |
| Incident | SAP S/4HANA → EWM outbound delivery IDoc status 51 submitted through the Next.js UI; HTTP 201 |
| Persistence | Incident `25a3a919-7ee4-4c43-a12c-96415a8c9881` stored in MongoDB and retrieved through the API |
| Triage | `status: "completed"`, `provider: "qwen"`, `synthetic: false`, `reason: null`; all nine `TriageResult` fields validated |
| Output counts | 3 probable root causes, 5 diagnostic steps, 5 recommended actions, 4 missing-information items, 3 uncertainty notes, `escalation_required: true` |
| UI | Incident detail page rendered the summary, root causes with evidence and confidence, diagnostics, actions, missing information, uncertainty notes and escalation status |

Scope: this one live incident verifies the integration path and strict response contract. It does
not establish model accuracy, quality, safety, production availability or evaluation results. No
evaluation report or accuracy metric may be updated from this single run.

## Notebook GPU hosting requirements

- **Kaggle GPU session:** the existing notebook's model-loading cells were run on Tesla T4 GPUs
  using `AutoModelForImageTextToText`, `torch.float16` and `device_map="auto"` on the fixed base
  revision. The local Mac never loads the weights. A Kaggle session is temporary and has usage
  limits; GPU availability is not guaranteed.
- **Unchanged model artifacts:** attach the existing adapter dataset archive and keep the
  existing model-loading cells (base `Qwen/Qwen3.5-2B` revision
  `15852e8c16360a2fea060d615a32b45270f8a8fc`, `PeftModel.from_pretrained`, eval mode, not
  trainable). Verify the archive checksum; do not retrain or modify the adapter.
- **Runtime packages:** `transformers`, `peft`, `accelerate`, `safetensors`, `zstandard` for
  loading/extracting the adapter and `fastapi`, `uvicorn` for the API cell. The notebook uses the
  existing `tokenizer.apply_chat_template`, one bounded deterministic generation
  (`max_new_tokens=900`, `do_sample=False`, `torch.inference_mode`) and a generation lock so
  concurrent requests do not share the GPU model state.
- **Secret:** store the bearer token as the Kaggle Secret `INTEGRAI_QWEN_API_KEY`; never print the
  token or the tunnel URL into notebook output, logs, docs or Git.
- **Network:** internet access is needed for dependency/model downloads not already cached and for
  the tunnel client. No paid hosting is required for the temporary path.

## 1. Start a fresh Kaggle notebook session

1. Open the notebook with the unchanged adapter archive and model configuration.
2. **Replace the notebook's existing API cell before starting the server.** The current notebook
   cell predates ADR-0011: it accepts `{"incident": ...}` and returns
   `{"status": "success", "triage": ..., "model": ...}`, and its `/health` returns
   `"status": "healthy"`. The backend requires the exact contract above, so copy
   [Appendix A](#appendix-a--notebook-server-cell) over the server cell, then run it. This reuses
   the notebook's already-loaded `model`, `tokenizer`, `BASE_MODEL`, `REVISION` and `ADAPTER_DIR`;
   it does not load the model again or modify the adapter.
3. Expose the temporary tunnel with bearer authentication for both `/health` and `/predict`
   (see [Appendix B](#appendix-b--temporary-tunnel-cell) for the Cloudflare Quick Tunnel cell and
   a free fallback if its DNS or connectivity fails).
4. Record the current tunnel base URL, bearer key and the adapter identifier actually reported by
   `/predict` metadata. Keep them in a local secret location; do not paste them into logs, shell
   history, docs or Git.
5. Remember the temporary-hosting limits: the Kaggle session can expire, the tunnel URL can change
   and the endpoint can sleep, cold-start, rate-limit or be unavailable. There is no production
   SLA or automatic renewal.

## 2. Configure the local API (do not commit values)

For Compose, edit the untracked local `.env` at the repository root:

```dotenv
INTEGRAI_MODEL_PROVIDER=qwen
INTEGRAI_QWEN_BASE_URL=<current temporary tunnel base URL>
INTEGRAI_QWEN_API_KEY=<bearer token>
INTEGRAI_QWEN_EXPECTED_ADAPTER=<adapter identifier reported by /predict metadata>
# Optional; defaults match the fixed identity and bounded timeouts:
# INTEGRAI_QWEN_EXPECTED_MODEL=Qwen/Qwen3.5-2B
# INTEGRAI_QWEN_EXPECTED_MODEL_REVISION=15852e8c16360a2fea060d615a32b45270f8a8fc
# INTEGRAI_QWEN_TIMEOUT_SECONDS=60
# INTEGRAI_QWEN_HEALTH_TIMEOUT_SECONDS=5
```

For a host-run API, set the same values in the untracked `apps/api/.env` (or process environment).
Do not place any of these values in `NEXT_PUBLIC_*` variables.

Recreate/restart the API so configuration is reloaded:

```bash
docker compose up -d --force-recreate api
```

If the Kaggle tunnel URL changes later, update `INTEGRAI_QWEN_BASE_URL` and restart the API again.

## 3. Verify live availability before claiming inference

1. Confirm API readiness: `GET http://localhost:8000/health/ready` returns ready.
2. Call `GET http://localhost:8000/api/v1/model/status`.
3. Expected live result when the notebook/tunnel is healthy:
   - `available: true`
   - `provider: "qwen"`
   - `model: "Qwen/Qwen3.5-2B"`
   - `synthetic: false`
   - `reason: null`
4. If `available` is `false`, stop and treat the run as blocked. Do not assume the endpoint works,
   do not switch silently to mock, and do not present a mocked result as real inference.

## 4. Run one incident through the full workflow

1. Submit a real technical incident through the local web UI (`/incidents`) or
   `POST /api/v1/incidents` using the documented seven request fields.
2. Verify the response was stored (HTTP 201) and inspect its `triage` object:
   - On success: `status: "completed"`, `provider: "qwen"`, `model: "Qwen/Qwen3.5-2B"`,
     `synthetic: false`, `reason: null`, and `result` has exactly the nine validated fields:
     `incident_category`, `severity`, `summary`, `probable_root_causes`,
     `diagnostic_steps`, `recommended_actions`, `missing_information`,
     `escalation_required`, `uncertainty_notes`.
   - On invalid/truncated/prose/duplicate-key/non-finite/metadata-mismatch/model-output failure:
     `status: "failed"` or `"unavailable"`, `result: null`, and only a safe reason. The incident
     must still be stored and no mock fallback result may appear.
3. Open `/incidents/[id]` and confirm the detail view shows the persisted triage state with the
   exact nine fields when completed, or the explicit unavailable/failed explanation with no
   fabricated analysis sections.
4. Re-run triage once from the detail view and confirm the same live-provider contract and honest
   state transitions.

## 5. Evidence and cleanup

- Only after a successful live run, record sanitized evidence: timestamp, model, revision, adapter
  identifier, sanitized request/response shape and the persisted triage state. Never record the
  bearer token, tunnel URL, raw secrets or unnecessary incident data.
- Do not update accuracy, quality or evaluation result reports from this run unless predictions
  were captured and scored through the approved offline evaluation harness with real model output.
- Stop the Kaggle notebook when finished. Reset `INTEGRAI_MODEL_PROVIDER=unavailable` (or remove
  the Qwen values) and restart the API so the default unavailable posture is restored.

## Verification checklist

- [ ] Fresh Kaggle session and temporary tunnel running.
- [ ] Notebook server cell replaced with the ADR-0011 contract from Appendix A.
- [ ] `/health` and `/predict` bearer-protected and matching the ADR-0011 contract.
- [ ] Local untracked env configured; API restarted; no secrets committed or logged.
- [ ] `GET /api/v1/model/status` reports live `available: true` for `qwen`.
- [ ] Incident submission and detail view show validated completed output.
- [ ] No fallback, no fabricated result and no unverified evaluation claim.
- [ ] Temporary notebook stopped and API restored to unavailable default.

## 6. Migration to a permanent GPU inference endpoint

The Kaggle notebook plus tunnel is an integration bridge, not a deployment target. To migrate
without changing the application contract:

1. **Provision permanent GPU hosting** (managed inference service, dedicated GPU runtime or
   in-cluster GPU node) with the same base model `Qwen/Qwen3.5-2B` revision
   `15852e8c16360a2fea060d615a32b45270f8a8fc` and unchanged adapter, or an approved retrained
   version under a new ADR. Do not select a paid provider without budget approval.
2. **Keep or explicitly version the API contract.** The backend expects bearer-protected
   `GET /health` → `{"status":"ok", ...}` and `POST /predict` → exact
   `{"raw_output": string, "metadata": {model, model_revision, adapter, hit_max_new_tokens}}`.
   If a permanent endpoint uses a different protocol, add a new `ModelProvider` implementation and
   ADR; keep strict parsing, metadata verification and the no-fallback rule unchanged.
3. **Productionize the service:** stable HTTPS DNS (no per-session tunnel), credentials stored in
   a secret manager and rotatable, TLS, rate limits, bounded concurrency, GPU/cold-start sizing,
   bounded request timeout and max-token limits that still report `hit_max_new_tokens` honestly,
   health/readiness monitoring, structured logs without raw incident content or secrets, alerting
   and rollback.
4. **Configure and verify:** set `INTEGRAI_MODEL_PROVIDER=qwen`, the permanent base URL, secret and
   expected adapter in the deployment secret store; keep `unavailable` as the default for
   unconfigured environments. Repeat the status and incident verification in steps 3–4 and check
   failure paths (401/403, timeout, 5xx, truncation, invalid output) produce honest `failed` or
   `unavailable` states with `result: null`.
5. **Retire the temporary path:** stop the Kaggle notebook, remove the Pinggy/Cloudflare tunnel
   steps and rotate the temporary bearer token. Establish evaluation, SLA and monitoring
   milestones separately; one verified incident and mocked tests do not establish accuracy.

## Appendix A — Notebook server cell

This replaces the notebook's existing authenticated API cell. It reuses the model, tokenizer and
adapter already loaded by the earlier notebook cells; do not re-run model loading. It returns the
**exact decoded model output** without fence stripping, JSON extraction, repair or schema
validation, because the backend owns parsing and rejects anything that is not raw JSON or one
surrounding fence.

```python
# IntegrAI — Phase 1 Cell 2 (ADR-0011 contract)
# Authenticated FastAPI server over the already-loaded Qwen + LoRA model.

import hmac
import threading
import time
from typing import Optional

import torch
import uvicorn
from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from kaggle_secrets import UserSecretsClient

required_variables = ["model", "tokenizer", "BASE_MODEL", "REVISION", "ADAPTER_DIR"]
missing_variables = [name for name in required_variables if name not in globals()]
if missing_variables:
    raise RuntimeError(f"Load the model before starting the API. Missing: {missing_variables}")

INTEGRAI_API_KEY = UserSecretsClient().get_secret("INTEGRAI_QWEN_API_KEY")
if not INTEGRAI_API_KEY:
    raise RuntimeError("INTEGRAI_QWEN_API_KEY secret is empty.")

API_HOST = "127.0.0.1"
API_PORT = 8000
MAX_NEW_TOKENS = 900

# Stable adapter identifier. Configure the backend with exactly this value in
# INTEGRAI_QWEN_EXPECTED_ADAPTER. It identifies the unchanged published adapter.
ADAPTER_ID = "mugeshbabu/integrai-incident-intelligence"

generation_lock = threading.Lock()

app = FastAPI(title="IntegrAI Incident Intelligence API", version="1.1.0")

SYSTEM_PROMPT = """
You are IntegrAI, an enterprise incident triage assistant.

Analyze the supplied IT, DevOps, SAP or enterprise integration incident.

Return ONLY one valid JSON object with exactly these nine fields:

{
  "incident_category": "string",
  "severity": "string",
  "summary": "string",
  "probable_root_causes": [
    {
      "cause": "string",
      "evidence": "string",
      "confidence": "string"
    }
  ],
  "diagnostic_steps": ["string"],
  "recommended_actions": ["string"],
  "missing_information": ["string"],
  "escalation_required": true,
  "uncertainty_notes": ["string"]
}

Rules:
- Do not include Markdown code fences.
- Do not add text outside the JSON object.
- Use only the supplied incident information and clearly label hypotheses.
- Never invent logs, transaction results or confirmed root causes.
- Include diagnostic steps and practical recommendations.
- Explain uncertainty where information is insufficient.
- Ensure all strings are valid JSON strings.
- Close every array and object.
"""


class PredictRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=160)
    description: str = Field(min_length=1, max_length=10000)
    category: str = Field(min_length=1, max_length=100)
    severity: str = Field(min_length=1, max_length=20)
    service: Optional[str] = Field(default=None, max_length=120)
    environment: Optional[str] = Field(default=None, max_length=120)
    raw_logs: Optional[str] = Field(default=None, max_length=20000)


class PredictMetadata(BaseModel):
    model_config = ConfigDict(extra="forbid")

    model: str
    model_revision: str
    adapter: str
    hit_max_new_tokens: bool


class PredictResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    raw_output: str
    metadata: PredictMetadata


def verify_api_key(authorization: Optional[str]) -> None:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing or invalid bearer token.")

    supplied_key = authorization[7:].strip()
    if not hmac.compare_digest(supplied_key, INTEGRAI_API_KEY):
        raise HTTPException(status_code=403, detail="Invalid API key.")


def build_incident_text(request: PredictRequest) -> str:
    lines = [
        f"Title: {request.title}",
        f"Category: {request.category}",
        f"Severity: {request.severity}",
    ]
    if request.service:
        lines.append(f"Service: {request.service}")
    if request.environment:
        lines.append(f"Environment: {request.environment}")

    lines.append(f"Description:\n{request.description}")

    if request.raw_logs:
        lines.append(f"Raw logs:\n{request.raw_logs}")

    return "\n".join(lines)


def run_model_inference(incident: str):
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": incident},
    ]

    prompt = tokenizer.apply_chat_template(
        messages,
        tokenize=False,
        add_generation_prompt=True,
    )

    inputs = tokenizer(prompt, return_tensors="pt").to(model.device)

    with torch.inference_mode():
        outputs = model.generate(
            **inputs,
            max_new_tokens=MAX_NEW_TOKENS,
            do_sample=False,
        )

    generated_tokens = outputs[0][inputs["input_ids"].shape[1]:]

    # Exact decoded output. Do not strip fences, extract JSON or repair anything here.
    raw_output = tokenizer.decode(generated_tokens, skip_special_tokens=True)

    # Generation stopped at the limit, so the output may be truncated. The backend rejects it.
    hit_max_new_tokens = bool(generated_tokens.shape[-1] >= MAX_NEW_TOKENS)

    return raw_output, hit_max_new_tokens


@app.get("/health")
def health(authorization: Optional[str] = Header(default=None)):
    verify_api_key(authorization)

    return {
        "status": "ok",
        "service": "integrai-qwen",
        "model_loaded": True,
        "model": BASE_MODEL,
        "model_revision": REVISION,
        "adapter": ADAPTER_ID,
        "gpu_available": torch.cuda.is_available(),
    }


@app.post("/predict", response_model=PredictResponse)
def predict(
    request: PredictRequest,
    authorization: Optional[str] = Header(default=None),
):
    verify_api_key(authorization)

    try:
        with generation_lock:
            raw_output, hit_max_new_tokens = run_model_inference(build_incident_text(request))
    except Exception as exc:
        # Never print raw output or the bearer key here.
        print("Inference error:", type(exc).__name__)
        raise HTTPException(status_code=502, detail="Model inference failed.")

    return PredictResponse(
        raw_output=raw_output,
        metadata=PredictMetadata(
            model=BASE_MODEL,
            model_revision=REVISION,
            adapter=ADAPTER_ID,
            hit_max_new_tokens=hit_max_new_tokens,
        ),
    )


uvicorn_config = uvicorn.Config(app, host=API_HOST, port=API_PORT, log_level="info")
uvicorn_server = uvicorn.Server(uvicorn_config)


def start_api_server():
    thread = threading.Thread(target=uvicorn_server.run, daemon=True)
    thread.start()

    for _ in range(30):
        if uvicorn_server.started:
            print("IntegrAI API server started.")
            print(f"Local address: http://{API_HOST}:{API_PORT}")
            print(f"Adapter identifier for INTEGRAI_QWEN_EXPECTED_ADAPTER: {ADAPTER_ID}")
            return
        if not thread.is_alive():
            raise RuntimeError("Uvicorn server stopped unexpectedly.")
        time.sleep(1)

    raise RuntimeError("API server startup timed out.")


def stop_api_server():
    uvicorn_server.should_exit = True
    print("IntegrAI API shutdown requested.")


start_api_server()
```

Optional local self-check inside Kaggle (this is the operator's own console, not application
evidence). Replace the notebook's old Cell 3 with the same seven-field payload the backend sends:

```python
import json
import requests
from kaggle_secrets import UserSecretsClient

api_key = UserSecretsClient().get_secret("INTEGRAI_QWEN_API_KEY")
headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}

print(requests.get("http://127.0.0.1:8000/health", headers=headers, timeout=30).json())

payload = {
    "title": "SAP S/4HANA to EWM outbound delivery IDoc status 51",
    "description": "Outbound delivery IDocs from SAP S/4HANA to decentralized EWM fail with status 51 (application document not posted). Warehouse shipment processing is blocked.",
    "category": "SAP integration",
    "severity": "HIGH",
    "service": "SAP EWM",
    "environment": "production",
    "raw_logs": "IDoc status 51: Application document not posted",
}

response = requests.post(
    "http://127.0.0.1:8000/predict", headers=headers, json=payload, timeout=600
)
body = response.json()
print("HTTP:", response.status_code)
print("metadata:", body.get("metadata"))
print("raw_output:\n", body.get("raw_output", ""))
```

If `metadata.hit_max_new_tokens` is `true`, the model did not finish within `MAX_NEW_TOKENS`; the
backend will honestly mark the triage `failed` and nothing is fabricated. Investigate prompt/output
length rather than bypassing the check.

## Appendix B — Temporary tunnel cell

The tunnel only forwards traffic; bearer authentication is enforced by the notebook API itself.
The 2026-12-18 verified run used a temporary Pinggy SSH HTTPS tunnel, which needs no account or
payment but has session-length limits, changes URL on reconnect and offers no SLA. The Cloudflare
Quick Tunnel cell below is an alternative free option; Kaggle DNS or connectivity has failed for it
before, so the cell verifies through an external DNS-over-HTTPS resolver before declaring success.

```python
# IntegrAI — Phase 1 Cell 4: temporary public tunnel (no account, no cost)
import os
import platform
import re
import shutil
import subprocess
import time
import urllib.request

import requests
from kaggle_secrets import UserSecretsClient

BIN_DIR = "/kaggle/working/bin"
CLOUDFLARED_BIN = os.path.join(BIN_DIR, "cloudflared")
LOCAL_API = "http://127.0.0.1:8000"

api_key = UserSecretsClient().get_secret("INTEGRAI_QWEN_API_KEY")
headers = {"Authorization": f"Bearer {api_key}"}

if not (os.path.isfile(CLOUDFLARED_BIN) and os.access(CLOUDFLARED_BIN, os.X_OK)):
    if platform.machine().lower() not in ("x86_64", "amd64"):
        raise RuntimeError(f"Unsupported architecture: {platform.machine()}")

    os.makedirs(BIN_DIR, exist_ok=True)
    url = (
        "https://github.com/cloudflare/cloudflared/"
        "releases/latest/download/cloudflared-linux-amd64"
    )
    request = urllib.request.Request(url, headers={"User-Agent": "integrai-kaggle-notebook"})
    temp_path = CLOUDFLARED_BIN + ".download"

    with urllib.request.urlopen(request, timeout=120) as response:
        with open(temp_path, "wb") as out:
            shutil.copyfileobj(response, out)

    os.chmod(temp_path, 0o755)
    os.replace(temp_path, CLOUDFLARED_BIN)

cloudflare_process = subprocess.Popen(
    [CLOUDFLARED_BIN, "tunnel", "--url", LOCAL_API, "--no-autoupdate"],
    stdout=subprocess.PIPE,
    stderr=subprocess.STDOUT,
    text=True,
    bufsize=1,
)

public_url = None
deadline = time.time() + 90

while time.time() < deadline:
    if cloudflare_process.poll() is not None:
        raise RuntimeError("Cloudflare process exited unexpectedly.")

    line = cloudflare_process.stdout.readline()
    if line:
        print(line.rstrip())
        match = re.search(r"https://[a-zA-Z0-9-]+\.trycloudflare\.com", line)
        if match:
            public_url = match.group(0)
            break

    time.sleep(0.2)

if not public_url:
    raise RuntimeError("Could not obtain a Cloudflare public URL.")

hostname = public_url.replace("https://", "").strip("/")
print("\nPublic API host:", hostname)

# Kaggle's own DNS has failed for trycloudflare.com before. Resolve through DoH first.
dns = requests.get(
    "https://cloudflare-dns.com/dns-query",
    params={"name": hostname, "type": "A"},
    headers={"accept": "application/dns-json"},
    timeout=15,
)
print("DoH status:", dns.json().get("Status"), "answers:", dns.json().get("Answer", []))

health = None
for attempt in range(1, 13):
    print(f"Public health attempt {attempt}/12")
    try:
        health = requests.get(f"{public_url}/health", headers=headers, timeout=20)
        print("HTTP:", health.status_code)
        if health.status_code == 200:
            print("INTEGRAI PUBLIC API IS READY:", health.json())
            break
    except requests.RequestException as exc:
        print("Not ready:", type(exc).__name__)
    time.sleep(5)

if health is None or health.status_code != 200:
    raise RuntimeError("Public tunnel health verification failed. Use the fallback below.")
```

**Free SSH tunnel options if Cloudflare Quick Tunnel stays unreachable.** These reverse tunnels
need no account and no payment, but each has its own limits (session length, changed URL, provider
interstitial pages) and none has an SLA. Treat them as temporary transports only:

```bash
# Verified on 2026-12-18: Pinggy HTTPS tunnel
ssh -o StrictHostKeyChecking=no -p 443 -R0:127.0.0.1:8000 a.pinggy.io

# Alternative: localhost.run
ssh -o StrictHostKeyChecking=no -R 80:127.0.0.1:8000 nokey@localhost.run
```

Whichever tunnel is used, the same `/health` verification must pass through the public URL with the
bearer header before configuring `INTEGRAI_QWEN_BASE_URL`. If a provider serves an HTML
interstitial instead of proxying the JSON API, discard it and try another option. Do not send the
bearer key over a plaintext `http://` tunnel unless you accept that exposure, and never paste the
tunnel URL or key into docs, commits, logs or chat.
