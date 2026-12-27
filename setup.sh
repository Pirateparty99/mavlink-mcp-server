#!/bin/bash
set -e

# Run from the repo root, regardless of where the script is called from
cd "$(dirname "$0")"

if ! command -v uv > /dev/null; then
    echo "uv is not installed. See https://docs.astral.sh/uv/getting-started/installation/" >&2
    exit 1
fi

# Create .venv and install the exact versions pinned in uv.lock
uv sync --locked
