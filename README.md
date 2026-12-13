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
