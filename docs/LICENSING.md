# Licensing

Wardline is licensed under the **GNU Affero General Public License v3.0 or later** (AGPL-3.0-or-later). Versions up to 0.1.0 were released under Apache-2.0, and those releases stay available under it.

## What it means for you

- **Using it, self-hosting it, changing it**: free, for any purpose, with no need to publish anything.
- **Giving copies to others**: include the licence and the source, as with the GPL.
- **Running a changed version as a service for other people**: offer those users the source of your changed version (section 13 of the licence). Running it only for yourself or inside your own organisation's private network for your own staff is still use, not distribution: check your own case if staff outside the organisation reach it.

This isn't legal advice. If your use depends on the details, ask a lawyer.

## Why AGPL

Wardline is server software that people self-host. Under a permissive licence, anyone can take it, improve it and run it as a closed hosted service without sharing those improvements. AGPL keeps the code and every hosted version of it open, which fits a project built on the idea that research tooling should stay inspectable by the people it's run for.

Other reasons:

- **Dependencies.** Wardline already installs igraph (GPL-2.0-or-later, through splink). GPL code can't be relicensed under Apache-2.0 alone, but it combines with GPLv3 and AGPLv3 ([Apache Software Foundation](https://www.apache.org/licenses/GPL-compatibility.html)). Everything else Wardline depends on (Apache, MIT, BSD, PSF, MPL-2.0, LGPL) is compatible with AGPL.
- **Consistency.** The sibling project chiron is AGPL-3.0-or-later too.
- **Cost of the change.** Every commit so far is by the maintainer or by automated dependency updates, so no one else's agreement was needed.

The trade-off: some companies ban AGPL code outright ([Google's policy](https://opensource.google/documentation/reference/using/agpl-policy)), so fewer of them will use or contribute to Wardline. That's acceptable for a project aimed at individuals and small teams who self-host.

Alternatives considered:

| Licence | Why not |
|---|---|
| Apache-2.0 / MIT | Allows closed hosted forks; and the GPL dependency already doesn't fit under it. |
| GPL-3.0 | No network clause: a hosted fork never "distributes", so it never has to share. |
| MPL-2.0 | File-level copyleft only; changes can stay in new closed files. |
| BSL, Elastic, SSPL | Not open source by the OSI definition, which the project promises to be. |

Plain-language summary of AGPL: [choosealicense.com](https://choosealicense.com/licenses/agpl-3.0/).

## Dependency check

`scripts/check_licenses.py` runs in CI after the package is installed. It reads the licence metadata of every installed Python package and fails the build if one isn't on its allow list of AGPL-compatible licences, or matches a known-incompatible one (GPL-2.0-only, SSPL, BUSL, Commons Clause, Elastic, proprietary). Run it yourself with `python scripts/check_licenses.py` in the same environment.

PyTorch comes from its CPU-only index (see `scripts/regenerate_lockfile.sh`). The default build pulls in NVIDIA's proprietary CUDA packages, which Wardline doesn't use, and the check fails if they come back. Installing from `pyproject.toml` without the lock file still gets the default build.

Packages it accepts only as named exceptions:

| Package | Metadata says | Why it's fine |
|---|---|---|
| igraph | "GPL" | Source headers say GPL version 2 or any later version, which is compatible. |

The check covers Python packages only. Other parts to review by hand:

- **globe/** npm packages (Cesium is Apache-2.0).
- **Container base images and system packages** (Debian packages, tesseract, poppler).
- **The optional nmap sidecar** (`docker/toolrunner`): nmap is a separate program under its own licence, called over a process boundary, and not part of Wardline's own image.
- **Model weights** downloaded at runtime (the embedding and reranking models), which carry their own licences.
- **Data sources**: their terms are listed in `THIRD_PARTY_NOTICES.md` and `globe/README.md`.

If the check fails: read the package's real licence (its repository's LICENSE file, not only the metadata). If it's compatible, add it to `EXCEPTIONS` in the script and to the table above. If it isn't, replace the package or keep it out of the default install.

## Before the first outside contribution

Decide how outside contributions are licensed before merging the first one, because it can't be undone for code already merged:

- **Contributions under the same licence, with a sign-off** (the [Developer Certificate of Origin](https://developercertificate.org/), `git commit -s`). Simple and familiar to contributors, but each contributor keeps their copyright, so Wardline can never be offered under other terms (for example a paid commercial licence for companies that won't accept AGPL) without every one of them agreeing.
- **A contributor licence agreement** that lets the maintainer relicense contributed code. Keeps the option of a commercial licence or a future licence change open, but adds paperwork and puts some contributors off.

Until this is decided, `CONTRIBUTING.md` says contributions are made under the project's licence.

## When to review

A scheduled workflow opens a "Licence review" issue every January with a checklist. Review sooner if:

- a new kind of dependency arrives (a bundled binary, model weights, a dataset, a published container image);
- someone proposes vendoring code from another project;
- outside contributors start sending code (any later licence change then needs their agreement, or a contributor agreement first);
- someone wants to offer Wardline as a hosted service, or a company asks for different terms;
- a dependency changes its licence.

If the review finds AGPL no longer fits, write down the reason in an issue, check who would need to agree (every contributor whose code is still in the tree), and only then change `LICENSE`, the `license` fields in `pyproject.toml` and `globe/package.json`, the README, this file and the check's allow list together.
