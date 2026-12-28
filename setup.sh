#!/bin/bash
set -e

# Run from the repo root, regardless of where the script is called from
cd "$(dirname "$0")"

if ! command -v uv > /dev/null; then
    echo "uv is not installed. See https://docs.astral.sh/uv/getting-started/installation/" >&2
    exit 1
fi

# OS packages for building pymavlink and its lxml dependency from source. This is
# only needed where there are no prebuilt wheels, such as 32-bit Raspberry Pi OS.
APT_PACKAGES=(gcc python3-dev libxml2-dev libxslt1-dev)

if command -v apt-get > /dev/null; then
    missing=()
    for pkg in "${APT_PACKAGES[@]}"; do
        if ! dpkg-query -W -f='${Status}' "$pkg" 2> /dev/null | grep -q "install ok installed"; then
            missing+=("$pkg")
        fi
    done

    if [ ${#missing[@]} -gt 0 ]; then
        echo "Installing OS packages: ${missing[*]}"
        sudo apt-get update
        sudo apt-get install -y "${missing[@]}"
    fi
else
    echo "apt-get not found, skipping OS packages. If pymavlink fails to build, install a C compiler and the Python, libxml2 and libxslt headers." >&2
fi

# Create .venv and install the exact versions pinned in uv.lock
uv sync --locked

# Create .env for Docker Compose, without overwriting one that already exists
if [ ! -f .env ]; then
    cp .env.example .env
    echo "Created .env from .env.example. Edit it before running Docker Compose."
fi
