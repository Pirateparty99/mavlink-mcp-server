#!/bin/bash
set -e

usage() {
    cat <<'EOF'
Usage: ./setup-rootless-docker.sh [--force]

Installs Docker in rootless mode, where the Docker daemon and containers run as your
user instead of root. Supports Debian, Ubuntu and Raspberry Pi OS. Run it as your
normal user; it uses sudo where needed.

If Docker already works as root, this leaves it alone, unless you use --force.

  --force     Set up rootless Docker next to a Docker that runs as root, and make it
              the default for your user. The other one keeps running, with its own
              images and containers.
  -h, --help  Show this help
EOF
}

force=false
for arg in "$@"; do
    case "$arg" in
        --force) force=true ;;
        -h | --help) usage; exit 0 ;;
        *) echo "Unknown option: $arg" >&2; usage >&2; exit 1 ;;
    esac
done

fail() {
    echo "Can't set up rootless Docker: $1" >&2
    exit 1
}

installed() {
    dpkg-query -W -f='${Status}' "$1" 2> /dev/null | grep -q "install ok installed"
}

is_rootless() {
    docker info --format '{{.SecurityOptions}}' 2> /dev/null | grep -q "name=rootless"
}

already_rootless=false
if is_rootless; then
    already_rootless=true
elif docker info > /dev/null 2>&1 && [ "$force" = false ]; then
    echo "Docker already works and isn't rootless, so leaving it as it is. To switch, run: ./setup-rootless-docker.sh --force"
    exit 0
fi

# Check everything that could stop the setup before changing anything
[ "$(id -u)" -ne 0 ] || fail "run this as your normal user, not as root or with sudo."
command -v apt-get > /dev/null || fail "this script needs apt-get. See https://docs.docker.com/engine/security/rootless/"
systemctl --user show-environment > /dev/null 2>&1 ||
    fail "can't reach your systemd user session. Log in directly or over SSH, not with su or sudo."
user="$(id -un)"

PACKAGES=(docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin docker-ce-rootless-extras
    uidmap dbus-user-session slirp4netns iptables procps acl)
missing=()
for pkg in "${PACKAGES[@]}"; do
    installed "$pkg" || missing+=("$pkg")
done

if [ ${#missing[@]} -gt 0 ]; then
    # Installing Docker's packages would remove these, along with anything using them
    conflicts=()
    for pkg in docker.io docker-compose docker-compose-v2 docker-doc docker-buildx podman-docker containerd runc; do
        if installed "$pkg"; then
            conflicts+=("$pkg")
        fi
    done
    [ ${#conflicts[@]} -eq 0 ] ||
        fail "these packages conflict with Docker's own. If you don't need them, remove them and try again: sudo apt-get remove ${conflicts[*]}"

    had_docker=false
    if installed docker-ce; then
        had_docker=true
    fi

    sudo apt-get update
    if ! apt-cache policy docker-ce | grep -q "Candidate: [0-9]"; then
        # shellcheck source=/dev/null
        . /etc/os-release
        case "$ID" in
            debian | ubuntu | raspbian) ;;
            *) fail "Docker has no packages for $ID. See https://docs.docker.com/engine/install/" ;;
        esac
        echo "Adding Docker's package repository"
        sudo apt-get install -y ca-certificates curl
        sudo install -m 0755 -d /etc/apt/keyrings
        sudo curl -fsSL "https://download.docker.com/linux/$ID/gpg" -o /etc/apt/keyrings/docker.asc
        sudo chmod a+r /etc/apt/keyrings/docker.asc
        sudo tee /etc/apt/sources.list.d/docker.sources > /dev/null <<EOF
Types: deb
URIs: https://download.docker.com/linux/$ID
Suites: $VERSION_CODENAME
Components: stable
Architectures: $(dpkg --print-architecture)
Signed-By: /etc/apt/keyrings/docker.asc
EOF
        sudo apt-get update
    fi

    echo "Installing packages: ${missing[*]}"
    sudo apt-get install -y "${missing[@]}"

    # The package starts Docker as root. Turn that off, but only if it's new here.
    if [ "$had_docker" = false ]; then
        sudo systemctl disable --now docker.service docker.socket
    fi
fi

# Containers' users and groups map to these ranges on the host
if ! grep -q "^$user:" /etc/subuid || ! grep -q "^$user:" /etc/subgid; then
    # Start after every range that's already in use
    start="$(awk -F: '$2 + $3 > max { max = $2 + $3 } END { print (max > 100000 ? max : 100000) }' /etc/subuid /etc/subgid)"
    range="$start-$((start + 65535))"
    grep -q "^$user:" /etc/subuid || sudo usermod --add-subuids "$range" "$user"
    grep -q "^$user:" /etc/subgid || sudo usermod --add-subgids "$range" "$user"
fi

if [ "$already_rootless" = true ]; then
    echo "Rootless Docker is already running"
else
    # Docker's setup tool needs this loaded. If it fails, the tool explains what to do.
    sudo modprobe nf_tables || true
    # Pick up the D-Bus service, if it was only just installed
    systemctl --user daemon-reload
    systemctl --user start dbus.socket ||
        fail "couldn't start D-Bus for your user. Log out, log back in and try again."

    install_args=()
    if [ "$force" = true ]; then
        install_args=(--force)
    fi
    # Creates and starts a systemd user service, and makes it the default for `docker`
    dockerd-rootless-setuptool.sh install "${install_args[@]}"
fi

# Keep Docker running without anyone logged in, and start it at boot
if [ "$(loginctl show-user "$user" --property=Linger --value 2> /dev/null)" != yes ]; then
    sudo loginctl enable-linger "$user"
fi

# Let containers use serial flight controllers. The container's dialout group (20) isn't
# the host's in rootless mode: container group N is the Nth ID in the user's range.
subgid_start="$(awk -F: -v user="$user" '$1 == user { print $2; exit }' /etc/subgid)"
container_dialout=$((subgid_start + 20 - 1))
RULES_FILE=/etc/udev/rules.d/99-rootless-docker-serial.rules
rules="# Created by setup-rootless-docker.sh: lets $user's rootless containers in the dialout group use serial ports
ACTION!=\"remove\", SUBSYSTEM==\"tty\", KERNEL==\"ttyACM*|ttyUSB*|ttyAMA*|ttyS*|ttyTHS*\", RUN+=\"/usr/bin/setfacl -m g:$container_dialout:rw %N\""
if [ "$(cat "$RULES_FILE" 2> /dev/null)" != "$rules" ]; then
    echo "Giving rootless containers access to serial ports"
    echo "$rules" | sudo tee "$RULES_FILE" > /dev/null
    sudo udevadm control --reload
    sudo udevadm trigger --action=change --subsystem-match=tty
fi

echo "Rootless Docker is ready."
if [ -n "${DOCKER_HOST:-}" ] && ! is_rootless; then
    echo "DOCKER_HOST is set to $DOCKER_HOST, which overrides rootless Docker. Unset it to use rootless Docker." >&2
fi
if [ "$force" = true ] && [ "$already_rootless" = false ]; then
    echo "Any containers in your other Docker are still running and keep their ports. To see them, run: docker --context default ps"
fi
