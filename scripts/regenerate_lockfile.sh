#!/usr/bin/env bash
# Regenerates requirements-lock.txt: every dependency of the package and its
# dev extra, resolved for the Docker images' Python (3.12, x86-64 Linux), with
# hashes so installs can use pip --require-hashes.
# Run this after changing pyproject.toml's dependencies, then commit the
# result; pass --upgrade to move every pin to its newest compatible
# version. torch is the CPU-only build: Wardline runs its models on the CPU, and
# the default build adds several GB of proprietary NVIDIA wheels. That build is
# on PyTorch's own index, so the lock names it for pip. Needs uv (https://docs.astral.sh/uv/); nothing gets installed.
set -euo pipefail
cd "$(dirname "$0")/.."

uv pip compile pyproject.toml --extra dev \
  --python-version 3.12 --python-platform x86_64-manylinux_2_28 \
  --torch-backend cpu \
  --no-header --no-annotate --generate-hashes --quiet -o requirements-lock.txt "$@"

# uv doesn't write the extra index itself; pip needs it to find torch's +cpu build.
sed -i '1i --extra-index-url https://download.pytorch.org/whl/cpu' requirements-lock.txt

echo "Wrote requirements-lock.txt ($(grep -c '^[a-z]' requirements-lock.txt) packages)."
