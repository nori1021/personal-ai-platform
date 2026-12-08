# API Reference (Phase 1)

Base URL: `http://127.0.0.1:8000/api/v1`
Interactive docs (Swagger UI): `http://127.0.0.1:8000/docs`, schema: `/openapi.json`

## Authentication

Every endpoint except `GET /health` requires an API key, sent in either of these headers:

```text
Authorization: Bearer pap_xxxxxxxx...
X-API-Key: pap_xxxxxxxx...
```

| Scope | Allows |
|---|---|
| `read` | status, metric history, model list, conversations (read only), active requests |
| `chat` | chat, generate, conversations, cancel |
| `models` | pull / delete / load / unload / set active model |
| `admin` | settings, API keys, logs; implies all other scopes |

Create the first key with the CLI (printed once, only the SHA-256 hash is stored):

```powershell
cd backend
.\.venv\Scripts\python.exe -m app.cli create-key --name my-admin --scopes admin
```

## Error format

```json
{ "error": { "code": "LLM_UNAVAILABLE", "message": "Cannot reach Ollama at ..." } }
```

| HTTP | code | When |
|---|---|---|
| 401 | `UNAUTHORIZED` | missing / wrong / revoked key |
| 403 | `FORBIDDEN` | key lacks the scope |
| 404 | `NOT_FOUND`, `MODEL_NOT_FOUND` | |
| 413 | (FastAPI default body) | body larger than `PAP_MAX_REQUEST_BODY_BYTES` |
| 422 | `VALIDATION_ERROR` | invalid input |
| 429 | `RATE_LIMITED`, `SERVER_BUSY` | rate limit / inference slot wait timed out (`Retry-After` header) |
| 502 | `LLM_ERROR` | Ollama returned an error |
| 503 | `LLM_UNAVAILABLE`, `INSUFFICIENT_MEMORY` | Ollama not reachable / not enough free RAM or VRAM |
| 504 | `LLM_TIMEOUT` | inference exceeded `request_timeout_seconds` |

In a stream, errors arrive as an `error` event with the same `code` / `message`.

## Endpoints

| Method | Path | Scope | Description |
|---|---|---|---|
| GET | `/health` | public | `{status, version, llm_connected, mock_mode}` only |
| GET | `/system/status` | read | server, Ollama, GPU/CPU/RAM, active model, running models, 24h stats, recent inference |
| GET | `/system/history` | read | in-memory metric samples (5 s interval, max 1 h) |
| POST | `/chat` | chat | chat completion (`stream: true` → SSE) |
| POST | `/generate` | chat | single prompt generation (`stream: true` → SSE) |
| GET | `/chat/requests` | read | running / queued inference requests |
| POST | `/chat/requests/{request_id}/cancel` | chat | cancel an in-progress inference |
| GET / POST | `/conversations` | read / chat | list / create |
| GET / PATCH / DELETE | `/conversations/{id}` | read / chat / chat | get with messages / rename, model, system prompt / delete |
| GET | `/conversations/{id}/export?format=markdown\|json` | read | export |
| POST | `/conversations/{id}/messages` | chat | send a message, streamed reply (SSE) |
| POST | `/conversations/{id}/regenerate` | chat | replace the last assistant reply (SSE) |
| GET | `/models` | read | installed, running, catalog, pulls, active model |
| POST | `/models/pull` | models | start a background download (202) |
| GET | `/models/pulls` | read | download progress |
| POST | `/models/pulls/cancel` | models | cancel a download |
| POST | `/models/load` / `/models/unload` | models | load into / remove from memory |
| PUT | `/models/active` | models | set the default model |
| DELETE | `/models/{model}` | models | delete an installed model |
| GET | `/auth/me` | any key | current key name and scopes |
| GET / PUT | `/settings` | admin | inference settings |
| GET | `/api-keys/scopes` | admin | scope descriptions |
| GET / POST | `/api-keys` | admin | list / create (raw key returned once) |
| POST | `/api-keys/{key_id}/revoke` | admin | revoke |
| GET | `/logs?kind=audit\|requests\|inference` | admin | logs |

Not implemented (Phase 1 scope excluded): `/classify`, `/summarize`, `/translate`, `/documents`,
`/knowledge/query`, `/agents/run`, `/tasks`, `/approvals`, `/benchmark`.

## Examples

### Chat (non-streaming, PowerShell)

```powershell
$h = @{ Authorization = "Bearer $env:PAP_API_KEY" }
$body = @{ messages = @(@{ role = "user"; content = "日本の首都は？" }) } | ConvertTo-Json -Depth 5
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/v1/chat -Headers $h `
  -ContentType "application/json; charset=utf-8" -Body ([Text.Encoding]::UTF8.GetBytes($body))
```

Response:

Response shape (field list; measured numbers are in `TEST_REPORT.md`):

```text
request_id, model, content, status ("completed" | "cancelled"), is_mock,
metrics: { model, provider, is_mock, time_to_first_token_ms, total_time_ms, load_duration_ms,
           input_tokens, output_tokens, tokens_per_second, gpu_offload_percent, processor }
```

Metrics that the runtime does not report are `null` (for example token counts of a cancelled run).

Request fields:

- `/chat`: `messages` (`role`: system / user / assistant, `content`), optional `model`, `stream`, `options`.
- `/generate`: `prompt`, optional `system`, `model`, `stream`, `options`.
- `options`: `temperature` (0–2), `max_output_tokens` (1–8192), `context_window` (256–32768). Omitted values use the Settings page defaults.

### Streaming (Python, standard library only)

```python
import json, os, urllib.request

req = urllib.request.Request(
    "http://127.0.0.1:8000/api/v1/chat",
    data=json.dumps({"messages": [{"role": "user", "content": "Hello"}], "stream": True}).encode(),
    headers={"Authorization": f"Bearer {os.environ['PAP_API_KEY']}", "Content-Type": "application/json"},
)
with urllib.request.urlopen(req) as resp:
    event = None
    for raw in resp:
        line = raw.decode().rstrip("\n")
        if line.startswith("event: "):
            event = line[7:]
        elif line.startswith("data: "):
            data = json.loads(line[6:])
            if event == "token":
                print(data["content"], end="", flush=True)
            elif event in ("completed", "cancelled", "error"):
                print("\n", event, data.get("metrics") or data)
```

SSE events: `start` (`request_id`, `model`, `provider`, `is_mock`) → `token` (`content`) … →
`completed` | `cancelled` (`content`, `metrics`) | `error` (`code`, `message`, partial `content`).
Conversation endpoints additionally send `user_message` first.
