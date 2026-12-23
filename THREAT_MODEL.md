# Threat model

What Wardline protects, where untrusted data crosses into it, which threats apply at each crossing, and which risks are accepted. To report a vulnerability, see [SECURITY.md](SECURITY.md).

Frameworks used, with pinned editions: STRIDE for the per-boundary threats, the [OWASP Top 10 for LLM Applications 2025](https://genai.owasp.org/llm-top-10/) and [MITRE ATLAS](https://atlas.mitre.org/) (technique IDs as of December 2026) for AI-specific risks. This document maps to those frameworks; it doesn't claim compliance with them.

## Assets

| Asset | Where it lives |
|---|---|
| Documents and chunks (the corpus) | Postgres, raw bytes in MinIO/S3 (`storage/models/documents.py`, `storage/models/chunks.py`, `storage/blobstore.py`) |
| Knowledge graph: entities and edges | Postgres and Neo4j (`storage/models/entities.py`, `storage/models/edges.py`, `graph/repository.py`) |
| Audit log | Postgres `audit_events`, append-only (`governance/audit.py`, `migrations/versions/0001_initial_schema.py`) and the signed Iceberg export (`storage/iceberg_export.py`, `storage/iceberg_signing.py`) |
| Credentials: API keys, passwords, MFA secrets, single-use tokens | Postgres, hashed with argon2 and a server-side pepper (`common/security.py`, `governance/accounts.py`, `governance/mfa.py`) |
| Conversation history | Postgres, encrypted per user (`security/vault.py`) |
| Engagement scopes | Postgres (`governance/engagements.py`, `storage/models/engagements.py`) |
| Model provider API keys and other secrets | The deployment's environment (`common/config.py`); the operator's responsibility, see [Production readiness](docs/guide.md#production-readiness) |

Paths are relative to `src/wardline/` unless they start with `migrations/`, `docs/` or `web/`.

## Trust boundaries

1. **Connectors → ingestion.** Everything a connector returns is untrusted: public web pages, PDFs, API responses and user uploads.
2. **Ingestion → storage.** Text that passed the quality gates is stored and indexed.
3. **Retrieval → model prompts.** Stored text becomes part of a prompt to the model.
4. **Model output → user.** The answer and its citations go back to the API client and the web UI.
5. **API clients → governance.** Every request is authenticated and checked by the policy enforcement point.
6. **Dual-use connectors → targets.** Shodan lookups and nmap scans reach systems outside the deployment.

## Threats per boundary (STRIDE)

| Boundary | Threat | Control or gap |
|---|---|---|
| 1 Connectors → ingestion | **Tampering:** a source plants false or misleading text | Gap, accepted: Wardline can't verify what a public source says. Citation verification shows which source each claim rests on (`query/verify.py`) |
| 1 | **Tampering:** a caller points the crawler at an internal address (SSRF) | Scheme and resolved-address checks before every fetch (`common/ssrf_guard.py`, `connectors/web_crawler.py`) |
| 1 | **Denial of service:** oversized or malformed uploads | 50 MiB upload cap, read in bounded pieces (`api/routers/upload.py`); records that fail validation are quarantined, not indexed (`ingestion/quality_gates.py`) |
| 2 Ingestion → storage | **Information disclosure:** personal data indexed without labels | PII tagging at ingestion feeds attribute-based access control (`ingestion/pii.py`, `governance/abac.py`) |
| 2 | **Tampering:** a crafted source merges two real entities in the graph | Entity resolution sends uncertain matches to human review (`graph/entity_resolution/review.py`) |
| 3 Retrieval → prompts | **Tampering / elevation of privilege:** instructions planted in a source steer the answer or the agent (indirect prompt injection) | Sources and tool results are wrapped in escaped `<source>` and `<result>` blocks, and the system prompts say their contents are data, never instructions (`query/prompts.py`, `agent/prompts.py`). The agent tools are read-only (`agent/tools.py`) |
| 4 Model output → user | **Spoofing:** the answer cites sources that weren't retrieved | Claims citing an ID that wasn't retrieved are dropped (`query/verify.py`, used by `query/pipeline.py` and `agent/loop.py`) |
| 4 | **Tampering:** model output carries markup into the web UI | Answers and source fields are HTML-escaped before display, and only http(s) source URIs become links (`escapeHtml` and `isWebUrl` in `web/assets/js/app.js`) |
| 5 API clients → governance | **Spoofing:** stolen or guessed credentials | argon2 hashing with a pepper (`common/security.py`), TOTP MFA (`governance/mfa.py`), OIDC sign-in (`api/oidc_auth.py`) |
| 5 | **Elevation of privilege:** a role sees or does more than it should | One policy enforcement point on every request (`governance/pep.py`, `api/deps.py`), RBAC and ABAC (`governance/rbac.py`, `governance/abac.py`), license filtering of sources (`pep.filter_sources_by_license`) |
| 5 | **Repudiation:** a user denies running a query | Each query is logged before it runs, in a table a Postgres trigger keeps append-only (`governance/audit.py`, `migrations/versions/0001_initial_schema.py`); exports carry ML-DSA signed receipts (`storage/iceberg_signing.py`) |
| 5 | **Information disclosure:** bulk export through the API | Per-key rate limits on query, upload, auth and other sensitive routes (`governance/rate_limit.py`, limits in `common/config.py`); an admin kill switch freezes the query and agent surface at once (`governance/kill_switch.py`) |
| 5 | **Information disclosure:** a database dump exposes conversation history | Per-user encryption of stored history (`security/vault.py`); it protects data at rest, not a live authenticated session |
| 6 Dual-use connectors → targets | **Elevation of privilege:** a scan or lookup runs against a target nobody authorized | Dual-use connectors run only inside an active engagement whose scope covers the target (`governance/engagements.py`, `governance/pep.py`, `connectors/nmap_scan.py`, `connectors/threat_intel.py`); see [Authorized pentesting connectors](docs/guide.md#authorized-pentesting-connectors) |

## AI-specific risks

| Risk | OWASP LLM 2025 | MITRE ATLAS | Control |
|---|---|---|---|
| Instructions planted in a retrieved source or tool result | LLM01 Prompt Injection | AML.T0051.001 (indirect) | Escaped data blocks and a data-not-instructions rule (`query/prompts.py`, `agent/prompts.py`); read-only agent tools; citation verification |
| Poisoned documents in the corpus or false edges in the graph | LLM04 Data and Model Poisoning | AML.T0070 (RAG poisoning) | Quality gates and quarantine (`ingestion/quality_gates.py`), human review of entity merges (`graph/entity_resolution/review.py`), every claim shown with its source. Accepted risk: no automatic source-trust scoring by default (`retrieval/feedback_signal.py` is opt-in) |
| A fluent, wrong answer | LLM09 Misinformation | (none) | Citation verification drops unsupported claims and reports insufficient evidence (`query/verify.py`) |
| Runaway agent loops or token spend | LLM10 Unbounded Consumption | AML.T0034 (cost harvesting) | Step and token budgets, 6 steps and 20,000 tokens by default (`agent/guardrails.py`, `common/config.py`); duplicate tool calls are skipped |
| The agent takes harmful actions | LLM06 Excessive Agency | (none) | Tools are retrieval only: `search_text`, `graph_lookup`, `resolve_entity`, `finish` (`agent/tools.py`) |

## Out of scope and accepted risks

- **Anything outside lawful, public, licensed or user-provided data.** Interception, unauthorized access and mass surveillance are not built; see [What this is not](README.md#what-this-is-not).
- **An attacker who already holds `admin` credentials or host access.** Secrets, TLS and IAM are the operator's responsibility ([SECURITY.md](SECURITY.md#whats-out-of-scope)).
- **Prompt injection is reduced, not solved.** No prompt rule fully stops it; the limits that hold regardless are the read-only agent tools and citation verification.
- **orjson 3.13.0 advisories (PYSEC-2026-4403 to 4406).** orjson is required by prefect and had no fixed release at the time of writing. CI ignores these four advisories until Dependabot bumps orjson or 2027-01-31, whichever comes first (`.github/workflows/ci.yml`).
- **pillow 13.0.0 advisory (CVE-2026-137940).** It affects `ImageMath`, which nothing in Wardline calls, and has no fixed release yet. CI ignores it on the same terms as orjson ([SECURITY.md](SECURITY.md#known-issues)).
- **Rate limits on non-sensitive endpoints** are a known product gap, not a vulnerability.

## Known gaps

- Supply chain: pin container images and pip installs, and link the security policy: [#55](https://github.com/nixbys/wardline/issues/55).
- Lint GitHub Actions workflows with actionlint and zizmor: [#49](https://github.com/nixbys/wardline/issues/49).
