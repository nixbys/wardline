# Security Policy

Wardline handles authentication, RBAC/ABAC, an immutable audit log, and
engagement-scoped dual-use connectors (Shodan lookups, active nmap scans) —
a real vulnerability here has real consequences. Please report privately, not
as a public issue.

What is trusted, where the trust boundaries are and which risks are accepted:
[THREAT_MODEL.md](THREAT_MODEL.md).

## Reporting a vulnerability

**Preferred**: use GitHub's private
[Report a vulnerability](../../security/advisories/new) flow (Security tab →
Advisories → "Report a vulnerability") on this repo. It reaches maintainers
directly without creating a public issue, and lets us coordinate a fix and a
disclosure timeline with you through the same thread.

**Fallback**: email **security@wardline.example** (placeholder — replace
with a real, monitored address before this repo takes outside contributions
at any scale). Include:

- What you found and where (file/endpoint/connector).
- Steps to reproduce, or a proof-of-concept if you have one.
- What you think the impact is (e.g. "any `viewer`-role user can read
  `internal-only`-tagged documents", not just "found a bug").

Please don't open a public GitHub issue for a suspected vulnerability until
a fix has shipped and we've agreed on disclosure — see below.

## What's in scope

- Auth/session handling, API-key hashing, MFA (`governance/accounts.py`,
  `governance/mfa.py`).
- RBAC/ABAC enforcement (`governance/rbac.py`, `governance/abac.py`) —
  anything that lets a role see/do more than it should.
- Engagement scoping (`governance/engagements.py`, `governance/pep.py`) —
  anything that lets a dual-use connector (`shodan`, `nmap`) run without a
  valid, in-scope engagement, or scan outside the authorized target.
- The audit log's append-only guarantee (the Postgres trigger backing
  `audit_events`).
- Injection, SSRF, deserialization, or auth-bypass issues anywhere in
  `src/wardline/api/` or `src/wardline/connectors/`.
- Dependency vulnerabilities with a real exploitation path in how this
  project actually uses the dependency (not just "a CVE exists upstream" —
  see `CHANGELOG.md`'s Security section for how past ones were triaged).

## What's out of scope

- The `nmap` connector performing a TCP-connect scan against a target you
  yourself supplied an engagement for — that's the documented, intended
  behavior of authorized-pentest tooling, not a vulnerability. See
  [The legal boundary](README.md#the-legal-boundary).
- Findings that require an attacker to already hold `admin` credentials or
  host-level access to the deployment (out of this project's threat model —
  see [Production readiness](docs/guide.md#production-readiness) for the
  secrets/TLS/IAM posture that's the operator's responsibility).
- Missing rate limits on non-security-sensitive endpoints (a known product
  gap, not a vulnerability).
- Anything in `.venv/`, generated caches, or other non-shipped local files.

## Known issues

- **orjson 3.13.0** (PYSEC-2026-4403, -4404, -4405, -4406): hash collisions, heap
  overflows and a use-after-free in `orjson.loads()`/`dumps()`. Wardline doesn't call
  orjson; Prefect, which runs the ingestion flows, does, and ingested content comes from
  outside sources, so these can't be ruled out as unreachable. Every orjson release from
  2.0.10 on is affected and no fixed release exists, so there's nothing to pin to. CI
  ignores these four IDs until a fix ships or 2027-01-31, whichever comes first. If
  there's still no fix in January, Prefect becomes an optional install so the default
  deployment doesn't carry orjson.
- **pillow 13.0.0** (CVE-2026-137940, GHSA-rr9w-vmjp-9cg9): integer division and modulo in
  `ImageMath` can raise a hardware exception and crash the process. `ImageMath` runs only
  when code calls it with an expression; opening, decoding or saving an image never does.
  Wardline only renders PDF pages to images for OCR, and neither Wardline nor pdf2image,
  pytesseract or transformers calls `ImageMath` (checked 2026-12-22), so it is unreachable
  from uploaded content.
  No fixed release exists yet. CI ignores this ID until Dependabot bumps pillow to a fixed
  version or 2027-01-31, whichever comes first.

## Supported versions

This project doesn't cut tagged releases yet (see `CHANGELOG.md`) — only the
tip of `master` is supported. Fixes land there; there's no backport policy
until versioned releases start.

## Disclosure timeline

We aim to acknowledge a report within 5 business days and to have a fix or a
mitigation plan within 90 days of confirming it, coordinating the public
disclosure date with the reporter. Credit is given in the fix's changelog
entry unless you'd rather stay anonymous.
