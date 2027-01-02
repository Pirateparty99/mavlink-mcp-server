#!/bin/bash
set -e

# Run from the repo root, regardless of where the script is called from
cd "$(dirname "$0")"

# Install uv if it's missing. Also check its install directory, which isn't on PATH yet
# if an earlier run installed uv in the same terminal.
export UV_INSTALL_DIR="${UV_INSTALL_DIR:-$HOME/.local/bin}"

uv_installed=false
if ! command -v uv > /dev/null && [ ! -x "$UV_INSTALL_DIR/uv" ]; then
    echo "uv not found, installing it to $UV_INSTALL_DIR"
    # Download fully before running, so a failed download stops the script
    if command -v curl > /dev/null; then
        installer="$(curl -LsSf https://astral.sh/uv/install.sh)"
    elif command -v wget > /dev/null; then
        installer="$(wget -qO- https://astral.sh/uv/install.sh)"
    else
        echo "Installing uv needs curl or wget. Install one of them, then run this script again." >&2
        exit 1
    fi
    sh -c "$installer"
    uv_installed=true
fi

# Only after installing: the installer doesn't set up PATH for new terminals if the
# directory is already on it
export PATH="$PATH:$UV_INSTALL_DIR"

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

if [ "$uv_installed" = true ]; then
    echo "uv was installed. Open a new terminal so it's on your PATH before running uv commands."
fi
