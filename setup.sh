#!/bin/bash
set -e

usage() {
    cat <<'EOF'
Usage: ./setup.sh [--auth token|password|oauth]

  --auth TYPE  Turn on one type of authentication and turn off the others, by
               commenting lines in and out in compose.yaml. Also uncomments its
               settings in .env, for you to edit:
                 token     AUTH_TOKEN
                 password  AUTH_USERNAME, AUTH_PASSWORD
                 oauth     OAUTH_ISSUER_URL, OAUTH_AUDIENCE
  -h, --help   Show this help
EOF
}

auth=""
while [ $# -gt 0 ]; do
    case "$1" in
        --auth) auth="${2:-missing}"; shift ;;
        --auth=*) auth="${1#*=}"; auth="${auth:-missing}" ;;
        -h | --help) usage; exit 0 ;;
        *) echo "Unknown option: $1" >&2; usage >&2; exit 1 ;;
    esac
    [ $# -eq 0 ] || shift
done

case "$auth" in
    "") auth_vars=() ;;
    token) auth_vars=(AUTH_TOKEN) ;;
    password) auth_vars=(AUTH_USERNAME AUTH_PASSWORD) ;;
    oauth) auth_vars=(OAUTH_ISSUER_URL OAUTH_AUDIENCE) ;;
    *) echo "--auth must be token, password or oauth" >&2; usage >&2; exit 1 ;;
esac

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
    echo "Created .env from .env.example."
fi

# Edit a file in place, in a way that works with both GNU and BSD sed
edit() {
    sed -E -i.bak "$1" "$2"
    rm "$2.bak"
}

if [ -n "$auth" ]; then
    # Comment out every type first: OAuth takes priority if it's left on
    for var in OAUTH_ISSUER_URL OAUTH_AUDIENCE OAUTH_RESOURCE_URL AUTH_TOKEN AUTH_USERNAME AUTH_PASSWORD; do
        edit "s/^( *)$var:/\\1#$var:/" compose.yaml
    done

    for var in "${auth_vars[@]}"; do
        edit "s/^( *)# *$var:/\\1$var:/" compose.yaml
        if ! grep -q "^ *$var:" compose.yaml; then
            echo "Couldn't find $var in compose.yaml. Add it under environment, then run this script again." >&2
            exit 1
        fi

        # Keep a value that's already set in .env
        if ! grep -q "^$var=" .env; then
            edit "s/^# *$var=/$var=/" .env
        fi
        # An older .env may not have the setting at all
        if ! grep -q "^$var=" .env; then
            { echo; grep "^#$var=" .env.example | sed 's/^#//'; } >> .env
        fi
    done
    echo "Turned on $auth authentication in compose.yaml and .env."
fi

# Pull the container images: the base image that the server is built on, and the
# simulator. Docker is optional, so problems here don't stop the script.
if ! docker compose version > /dev/null 2>&1; then
    echo "Docker with the Compose plugin not found, skipping container images." >&2
elif ! docker info > /dev/null 2>&1; then
    echo "Can't connect to Docker, skipping container images. Check that it's running and that your user is allowed to use it." >&2
else
    echo "Pulling container images"
    base_image="$(awk '$1 == "FROM" { print $2; exit }' Dockerfile)"
    docker pull "$base_image" ||
        echo "Couldn't pull $base_image. Docker will try again when it builds the server." >&2
    # The server's own image is built here, not pulled, so leave it out
    docker compose --profile sim pull --ignore-buildable ||
        echo "Couldn't pull the simulator image. Docker will try again when you start the simulator." >&2
fi

case "$auth" in
    token) auth_step="       - AUTH_TOKEN: replace the example with a random value, from: openssl rand -hex 32" ;;
    password) auth_step="       - AUTH_USERNAME and AUTH_PASSWORD: replace the examples with your own" ;;
    oauth) auth_step="       - OAUTH_ISSUER_URL and OAUTH_AUDIENCE: from your authorization server
       - OAUTH_RESOURCE_URL: only if clients don't use http://localhost:8000. Also
         uncomment it in compose.yaml" ;;
    *) auth_step="       - Authentication: without it, anyone who can reach port 8000 can use the
         server. To set it up, run: ./setup.sh --auth token|password|oauth" ;;
esac

cat <<EOF

Setup complete. Next steps:
  1. Edit .env for your setup:
       - FLIGHT_CONTROLLER_DEVICE: your flight controller, from: ls -l /dev/serial/by-id/
$auth_step
  2. Build and start the server:
       docker compose up -d --build
  3. Check that it's running:
       docker compose logs -f

No flight controller? See "Using a simulated drone" in README.md.
EOF

if [ "$uv_installed" = true ]; then
    echo
    echo "uv was installed. Open a new terminal so it's on your PATH before running uv commands."
fi
