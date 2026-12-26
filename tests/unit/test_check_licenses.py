"""The dependency licence check accepts compatible licences and rejects the rest."""

import importlib.util
from pathlib import Path

import pytest

_SPEC = importlib.util.spec_from_file_location(
    "check_licenses", Path(__file__).resolve().parents[2] / "scripts" / "check_licenses.py"
)
check_licenses = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(check_licenses)


@pytest.mark.parametrize(
    "licence",
    [
        "Apache-2.0",
        "MIT",
        "BSD-3-Clause",
        "MPL-2.0",
        "LGPL-3.0-only",
        "LGPL-2.0-only",
        "GPL-2.0-or-later",
        "GPL-3.0-or-later",
        "AGPL-3.0-or-later",
        "Apache Software License; BSD License",
        "Python Software Foundation License",
    ],
)
def test_compatible_licences_pass(licence):
    ok, _ = check_licenses.verdict("somepkg", licence)
    assert ok


@pytest.mark.parametrize(
    "licence",
    [
        "GPL-2.0-only",
        "SSPL-1.0",
        "BUSL-1.1",
        "Elastic License 2.0",
        "LicenseRef-NVIDIA-Proprietary",
        "Proprietary",
        "",
        "Copyright (c) Someone",
        "Copyright (c) Jane Smith",
    ],
)
def test_incompatible_or_unknown_licences_fail(licence):
    ok, _ = check_licenses.verdict("somepkg", licence)
    assert not ok


def test_named_exceptions_pass():
    assert check_licenses.verdict("igraph", "GPL")[0]
    assert check_licenses.verdict("wardline", "")[0]


def test_cuda_wheels_fail():
    # The lock uses the CPU-only torch build; the default build brings these back.
    assert not check_licenses.verdict("nvidia-cublas", "LicenseRef-NVIDIA-Proprietary")[0]


def test_installed_environment_passes():
    assert check_licenses.main() == 0
