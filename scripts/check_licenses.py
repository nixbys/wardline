"""Check that every installed Python package is licence-compatible with AGPL-3.0.

Run it inside the environment wardline is installed in:

    python scripts/check_licenses.py

It reads each package's own metadata (License-Expression, then the trove
classifiers, then the License field), so it needs nothing beyond the standard
library. A package passes when its licence is on the allow list, or when it is
named in EXCEPTIONS with the reason it is fine. Anything else fails the run:
add it to EXCEPTIONS only after reading its licence, and record why in
docs/LICENSING.md.
"""

from __future__ import annotations

import re
import sys
from importlib import metadata

# Licences that can be combined with AGPL-3.0-or-later. Matched against the
# normalised text, so "Apache Software License" and "Apache-2.0" both pass.
ALLOWED = (
    "0bsd",
    "apache",
    "artistic",
    "bsd",
    "cc0",
    "hpnd",
    "isc",
    "lgpl",
    "mit",
    "mpl",
    "mozilla public license 2.0",
    "psf",
    "python software foundation",
    "unlicense",
    "zlib",
    "zpl",
    "gnu lesser general public license",
    "gnu affero general public license v3",
    "agpl-3.0",
    "gpl-3.0",
    "gnu general public license v3",
    "gpl-2.0-or-later",
    "gplv2+",
    "gnu general public license v2 or later",
)

# Licences that are never compatible, even if an allowed word also appears.
DENIED = (
    "gpl-2.0-only",
    "sspl",
    "server side public license",
    "busl",
    "business source",
    "commons clause",
    "elastic license",
    "proprietary",
    "licenseref-nvidia",
)

# Packages checked by hand. Keep each reason short and the full story in
# docs/LICENSING.md.
EXCEPTIONS = {
    # Metadata says only "GPL"; the source headers say version 2 or later.
    "igraph": "GPL-2.0-or-later per source headers",
    # NVIDIA CUDA runtime wheels pulled in by the default (CUDA) torch build.
    # Wardline does not ship them: users install them from PyPI themselves.
    # Removed once torch comes from the CPU-only index.
    "cuda-toolkit": "NVIDIA CUDA, installed by the user from PyPI, not redistributed",
}
NVIDIA_PREFIX = "nvidia-"
NVIDIA_REASON = "NVIDIA CUDA, installed by the user from PyPI, not redistributed"

SELF = {"wardline"}


def licence_text(dist: metadata.Distribution) -> str:
    """Return the most specific licence statement a package makes."""
    meta = dist.metadata
    expression = meta.get("License-Expression")
    if expression:
        return expression
    classifiers = [
        c.split("::")[-1].strip()
        for c in meta.get_all("Classifier") or []
        if c.startswith("License ::") and c.split("::")[-1].strip() != "OSI Approved"
    ]
    if classifiers:
        return "; ".join(classifiers)
    # The free-text field comes last: some packages paste a whole licence or
    # a copyright line here. Keep the first line.
    field = (meta.get("License") or "").strip()
    if field and field.upper() != "UNKNOWN":
        return field.splitlines()[0]
    return ""


def _mentions(text: str, words: tuple[str, ...]) -> bool:
    """True if any of words appears as a whole word ("mit" not in "smith")."""
    return any(re.search(rf"(?<!\w){re.escape(w)}(?!\w)", text) for w in words)


def verdict(name: str, licence: str) -> tuple[bool, str]:
    """Decide whether one package passes. Returns (ok, reason)."""
    if name in SELF:
        return True, "this project"
    if name in EXCEPTIONS:
        return True, f"exception: {EXCEPTIONS[name]}"
    if name.startswith(NVIDIA_PREFIX):
        return True, f"exception: {NVIDIA_REASON}"
    text = re.sub(r"\s+", " ", licence.lower())
    if not text:
        return False, "no licence metadata"
    if _mentions(text, DENIED):
        return False, f"not compatible: {licence}"
    if _mentions(text, ALLOWED):
        return True, licence
    return False, f"not on the allow list: {licence}"


def main() -> int:
    failures = []
    seen = set()
    for dist in metadata.distributions():
        name = (dist.metadata.get("Name") or "").lower().replace("_", "-")
        if not name or name in seen:
            continue
        seen.add(name)
        ok, reason = verdict(name, licence_text(dist))
        if not ok:
            failures.append(f"{name} {dist.version}: {reason}")
    if failures:
        print("Licence check failed. Read each licence, then update EXCEPTIONS")
        print("and docs/LICENSING.md, or replace the package:")
        for line in sorted(failures):
            print(f"  {line}")
        return 1
    print(f"Licence check passed: {len(seen)} packages.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
