# Scholar Planet KaaS — Enterprise Knowledge Transformation

**Transform institutional knowledge into validated, deployable digital knowledge services.**

The enterprise prototype focuses on the knowledge lifecycle: register source versions, select a business objective and audience, draft an evidence-linked knowledge package, review and publish it, and suspend stale publications when a source changes. Customer applications consume approved packages through a REST API.

## API-first prototype

The new service in `kaas_api_starter/` is isolated from the existing experimental media generation Studio. It does not share the legacy database, credentials or routes.

```bash
cd kaas_api_starter
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
export KAAS_DB=knowledge_lifecycle.sqlite3
export KAAS_API_KEYS="$(python -c 'import secrets,json; print(json.dumps({secrets.token_urlsafe(32):{"tenant":"pilot","role":r} for r in ("editor","reviewer","consumer")}))')"
# Inspect credentials locally only; never commit them.
uvicorn knowledge_api:app --host 127.0.0.1 --port 8001
```

Swagger: http://127.0.0.1:8001/docs. Authenticate using X-API-Key. The environment variable is a JSON mapping of unique secrets to tenant and role. Provision distinct keys per tenant and role. No default keys are provided.

| Endpoint | Role | Purpose |
|---|---|---|
| GET /v1/recipes | Any | Discover business recipes |
| GET /v1/sources | Editor/reviewer | Tenant source registry |
| POST /v1/sources | Editor | Register extracted text |
| POST /v1/sources/{id}/versions | Editor | Update text and identify impacted packages |
| POST /v1/packages | Editor | Create evidence-linked draft |
| GET /v1/packages | Editor/reviewer | List recent packages |
| GET /v1/packages/{id} | Editor/reviewer | Inspect draft, evidence and impact |
| POST /v1/packages/{id}/approve | Reviewer | Approve a current draft |
| POST /v1/packages/{id}/publish | Reviewer | Publish an approved package |
| GET /v1/published/{id} | Consumer/editor/reviewer | Retrieve a current publication |
| GET /v1/impact | Editor/reviewer | List stale dependencies |

Admin keys can exercise all roles within their own tenant.

### Example workflow

1. Register a source with JSON `{"title":"Staff handbook","text":"Complete safety orientation before work."}`.
2. Create a package with JSON `{"recipe":"employee_onboarding","audience":"New employees","objective":"Safety orientation","source_ids":["SOURCE_ID"]}`.
3. Review the evidence (exact text offsets, source version and SHA-256), then approve with JSON `{"note":"Verified for accuracy and suitability"}`.
4. Publish and integrate the published-package GET endpoint into your client application.
5. Update the source with JSON `{"text":"Updated safety procedure."}`. Affected publications return HTTP 409 until a replacement package is generated, reviewed and published. Downstream references must be updated manually; previously downloaded copies cannot be recalled.

Run tests from `kaas_api_starter/`: `python -m unittest discover -s tests -v`.

### Enterprise console

Start the API first. In a separate terminal within the same folder run `streamlit run enterprise_console.py --server.port 8502`. The console uses the REST endpoints and a manually supplied role-specific key. It is a local pilot interface, not an identity provider.

## Existing generation modules (legacy prototype)

The original `python_app/` remains available: Streamlit UI, PDF extraction/OCR, configurable LLM providers, notes, MCQs, presentations, video, podcasts and credit sanctioning. Run locally with `pip install -r python_app/requirements.txt`, then from `python_app/` use `streamlit run app.py` or `uvicorn api:app --host 127.0.0.1 --port 8000`. Do not expose this legacy API as a secure enterprise endpoint.

## Implementation boundaries

The new service is a local SQLite prototype with static environment keys and extractive, keyword-ranked source excerpts. It creates reference notes, workbook prompts and review checklists; it does not yet generate AI MCQs, videos or simulations. Recipe names indicate intended workflows, not full automated training programs. Version changes invalidate packages conservatively at source level, not claim level. Source text is plaintext unless storage encryption is configured. No production confidentiality or regulatory compliance claims are made.

Next: integrate tenant-scoped PDF/Docling ingestion and hybrid RAG; adapt existing media generators with evidence validation and durable jobs; add reviewer identities, audit history, enterprise identity, key rotation, encrypted storage, quotas, tenant-specific credits, deletion and retention, stable publishing channels, signed webhooks and downstream analytics. Keep legacy and new APIs isolated until reviewed and migrated.


## CPU multimedia engine (experimental)

The upgraded legacy renderers also serve the API-first preview route. They create editable PowerPoint slides with distinct cover, card, process, comparison and takeaway layouts; videos reveal cards with short fades and a progress bar at 720p/24 FPS. Podcast synthesis strips speaker labels and common stage directions, selects separate voices and inserts variable pauses; voice failures are explicit. These are deterministic visual templates, not AI image generation, full motion-graphics design, or native expressive multi-speaker speech.

### Setup

Use Python 3.11 or 3.12. Install FFmpeg and DejaVu fonts (Ubuntu: sudo apt-get install ffmpeg fonts-dejavu-core espeak-ng). From the repository root:

    python -m pip install -r python_app/requirements.txt
    # CPU-local voice; install CPU PyTorch appropriate to the machine first if needed
    python -m pip install -r python_app/requirements-local-voice.txt
    ollama pull qwen3.5:4b
    export KAAS_OLLAMA_MODEL=qwen3.5:4b
    export KAAS_OLLAMA_URL=http://127.0.0.1:11434
    export KAAS_OLLAMA_CONTEXT=8192
    export KAAS_OLLAMA_OUTPUT=4096
    export KAAS_OLLAMA_THREADS=4
    export KAAS_RENDER_THREADS=2
    export KAAS_TTS_PROVIDER=kokoro

Kokoro uses local CPU inference after model/voice downloads. The initial model download requires internet. The optional online Edge TTS provider is selected by KAAS_TTS_PROVIDER=edge; the new enterprise API will refuse it unless KAAS_ALLOW_EXTERNAL_TTS=1 is also set. Edge TTS is experimental, not an enterprise SLA. Review data processing terms and obtain customer authorization before sending proprietary text externally. Use separate provider credentials where applicable. No silent gTTS fallback.

Benchmark qwen3.5:9b only if memory and latency allow. Model tags depend on Ollama version. Default Studio model is Qwen 3.5 4B; media plans are schema-validated and invalid plans fail instead of being billed as successful artifacts. Older custom prompt templates are augmented with media directions; reset/adjust them if they conflict. Legacy API remains insecure for multi-tenant use.

### B2B preview endpoint

POST /v1/packages/{package_id}/media-preview/{kind}, where kind is keynotes, video or podcast. Use an editor or reviewer X-API-Key. The server builds a schema-validated plan from the package's evidence using its configured Ollama endpoint, renders the binary and checks source versions again before returning. Evidence IDs are checked for membership, not factual entailment; a human must verify all outputs. It returns an unapproved review preview with Cache-Control: no-store, not a published asset. Consumers cannot call this endpoint. Use one API worker for the CPU pilot: concurrent preview requests in that process return 429. The endpoint is synchronous, with no durable job queue, artifact approval or storage yet. Do not deploy it to public production without those controls.

### Tests

From python_app: python -m unittest discover -s tests -v
From kaas_api_starter: python -m unittest discover -s tests -v

Tests cover layout bounds, editable PPT, speaker cleanup, two-speaker validation and explicit TTS failure. Live model and voice quality, video performance, and memory use still require benchmarking on the target VM. Fonts are currently English-oriented; multilingual fonts and voice mapping require additional work.
