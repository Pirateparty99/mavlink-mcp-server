# mavlink-mcp-server
This project is used to create an MCP server that will run on a companion computer attached to a drone. The MCP server will expose tools that can initially get basic telemetry from a drone using Mavlink queries.

## Setup
Clone this repo and run the setup script from it:

```bash
./setup.sh
```

This installs [uv](https://docs.astral.sh/uv/) to `~/.local/bin` if it's not found, using its official installer. If it does, open a new terminal afterwards so `uv` is on your `PATH`.

On Debian-based systems, it also installs any missing OS packages needed to build pymavlink, which may ask for your `sudo` password. It then installs the dependencies pinned in `uv.lock` into `.venv/`. It needs internet access the first time.

It also creates `.env` from `.env.example`, if `.env` doesn't already exist. That file is read by `docker compose` (see `Running in Docker` below); edit it to set up the flight controller connection or authentication before you need them, or leave it as all comments until you do.

If Docker doesn't already work, it installs it in rootless mode (see `Rootless Docker` below). To leave Docker out, use `./setup.sh --skip-docker-setup`.

If Docker with the Compose plugin is available, it also pulls the container images: the base image the server is built on, and the PX4 simulator. Otherwise, it skips them. The server's own image isn't pulled; `docker compose up -d --build` builds it.

When it finishes, it prints the next steps.

To set how the Docker server connects to the flight controller, choose a connection type and, optionally, a port:

```bash
./setup.sh --connection serial --port /dev/ttyUSB0 --baud 921600
```

| Type | `--port` | `--baud` |
|---|---|---|
| `serial` | Device path. Defaults to `FLIGHT_CONTROLLER_DEVICE` in `.env`, or else `/dev/ttyACM0`. | Baud rate. Needed for UART, not for USB. |
| `ethernet` | UDP port to listen on. Defaults to `14550`. | Not used. |

This switches the matching lines in `compose.yaml` and replaces `MAVLINK_CONNECTION` in `.env`. For `serial`, it also replaces `FLIGHT_CONTROLLER_BAUD`, plus `FLIGHT_CONTROLLER_DEVICE` if you give a port. You can run the script again to change the connection.

To set up authentication for the Docker server too, choose a type. You can combine this with `--connection`:

```bash
./setup.sh --auth token
```

| Type | Settings to edit in `.env` | Details |
|---|---|---|
| `token` | `AUTH_TOKEN` | `Requiring a shared-secret token` |
| `password` | `AUTH_USERNAME`, `AUTH_PASSWORD` | `Getting the bearer token from a username and password` |
| `oauth` | `OAUTH_ISSUER_URL`, `OAUTH_AUDIENCE` | `Requiring an OAuth token` |

This uncomments the settings in `compose.yaml` and `.env`, and comments out the other types in `compose.yaml`. Values already set in `.env` are kept. Replace the example values before starting the server: they're public, so they don't protect it. You can run the script again to switch types.

## Running
```bash
uv run python app/server.py
```

The server communicates over stdio, so it prints nothing and waits for an MCP client to connect. Add `--no-sync` after `uv run` when running offline.

Outside Docker, set `MAVLINK_CONNECTION` to the flight controller's address:

| Connection | `MAVLINK_CONNECTION` |
|---|---|
| USB | `/dev/ttyACM0` |
| Serial (UART), with its baud rate | `/dev/ttyUSB0,921600` |
| Ethernet or simulator | `udpin:0.0.0.0:14550` |

## Tools
| Tool | Purpose |
|---|---|
| `ping` | Checks that the server is responding. |
| `get_telemetry` | Returns the drone's status, battery, GPS, position, attitude and speed. |

`get_telemetry` returns null for anything the flight controller isn't sending. The server only listens to the flight controller and never sends it anything.

## Running in Docker
This is how to run the server on the companion computer. It needs Docker with the Compose plugin, which `setup.sh` installs, but not uv.

1. Connect the flight controller over USB and find its device path:

   ```bash
   ls -l /dev/serial/by-id/
   ```

2. Save the path in a `.env` file next to `compose.yaml` (copy it from `.env.example` first if it doesn't exist yet). Paths in `/dev/serial/by-id/` stay the same between reboots, unlike `/dev/ttyACM0`, which is the default if you skip this step.

   ```bash
   echo 'FLIGHT_CONTROLLER_DEVICE=/dev/serial/by-id/<your device>' >> .env
   ```

3. Build and start the server:

   ```bash
   docker compose up -d --build
   ```

The server listens on every interface, so MCP clients connect to `http://localhost:8000/mcp` from the companion computer itself, or `http://<companion computer>:8000/mcp` from elsewhere. Without OAuth or a shared-secret token (see below), that means anyone who can reach the port has full, unauthenticated access. Run `docker compose logs -f` to see the logs and `docker compose down` to stop the server.

A session closes after 15 minutes with no requests on it; a well-behaved client reconnects by opening a new one, with no need to reauthenticate separately.

Inside the container, the flight controller has the same path as on the host. The container won't start if the device is missing. If you unplug and reconnect it, run `docker compose up -d --force-recreate`.

### Rootless Docker
In rootless mode, the Docker daemon and its containers run as your user instead of root, so a compromised container has less access to the computer. `setup.sh` sets this up if Docker doesn't already work. You can also run it on its own:

```bash
./setup-rootless-docker.sh
```

It supports Debian, Ubuntu and Raspberry Pi OS, and may ask for your `sudo` password. It:

- Installs Docker from Docker's own package repository, along with what rootless mode needs.
- Starts Docker as your user, including at boot, and makes it the default for `docker` commands.
- Adds a `udev` rule that lets your containers in the `dialout` group use serial ports. Without it, they can't open a USB or UART flight controller.

If Docker already works as root, the script leaves it alone. To switch, run `./setup-rootless-docker.sh --force`. Your old Docker keeps running, with its own images and containers, so stop the server there first with `docker compose down`, or both will try to use port 8000.

To see which one you're using, run `docker context ls`. To control the rootless one, use `systemctl --user`, such as `systemctl --user restart docker`.

### Testing telemetry
With the flight controller connected and the server running, call `get_telemetry` from inside the container. This needs nothing else installed:

```bash
docker compose exec -T mavlink-mcp python - <<'PY'
import anyio
from mcp import Client

async def main():
    async with Client("http://localhost:8000/mcp") as client:
        result = await client.call_tool("get_telemetry", {})
        print(result.content[0].text)

anyio.run(main)
PY
```

The server takes several seconds to start, so wait and try again if the connection fails. A working setup prints JSON like this (shortened, with line breaks added):

```json
{
  "system_id": 1,
  "vehicle_type": "HEXAROTOR",
  "autopilot": "PX4",
  "armed": false,
  "flight_mode": "LOITER",
  "position": null,
  "attitude": {
    "age_s": 1.4,
    "roll_deg": -0.11,
    "pitch_deg": 1.6,
    "yaw_deg": 233.08
  }
}
```

To check that the data is live, tilt or turn the drone by hand with the propellers removed, then run the command again. The attitude should change, and `age_s` shows how old each reading is. `position` is null until the drone has a position estimate, which usually needs a GPS fix.

If it doesn't work, check `docker compose logs`, then:

| Problem | What to check |
|---|---|
| `Cannot read from /dev/...` | Over USB, check `FLIGHT_CONTROLLER_DEVICE` in `.env`. In rootless Docker, `Permission denied` means containers can't use the serial port: run `./setup-rootless-docker.sh` again. Over Ethernet, set `MAVLINK_CONNECTION` in `.env`. Then run `docker compose up -d`. |
| `No heartbeat received` over USB | PX4's `SYS_USB_AUTO` parameter should be `2` (MAVLink), which is the default. The server only listens, so it can't trigger auto-detection. |
| `No heartbeat received` over Ethernet | PX4 must send to this computer on UDP port 14550, and no other program here, such as QGroundControl, can be using that port. |
| Some values are null | The flight controller isn't sending them, or hasn't yet. Wait 15 seconds and try again. |

### Developing in Docker
To try out code changes without rebuilding the image each time, run:

```bash
docker compose watch
```

This starts the server, then restarts it whenever you change a file in `app/`. It also rebuilds the image when `uv.lock` changes. Run `docker compose up -d --build` afterwards to build your final changes into the image.

### Requiring an OAuth token
The server can require clients to send an OAuth access token, so only authorized requests get through. It only checks tokens; it doesn't issue them, so you need an existing authorization server (Auth0, Keycloak, Okta, etc.) with this MCP server registered as an API.

1. In the authorization server, register this MCP server as an API (sometimes called a "resource") and note its issuer URL and audience identifier.
2. Save them in `.env`, next to `compose.yaml`:

   ```bash
   cat >> .env <<'EOF'
   OAUTH_ISSUER_URL=https://<your tenant>/
   OAUTH_AUDIENCE=<the audience identifier you registered>
   EOF
   ```

3. If clients won't reach the server at `http://localhost:8000` (for example, it's behind a reverse proxy with TLS), also set `OAUTH_RESOURCE_URL` in `.env` to the URL they'll actually use.
4. In `compose.yaml`, uncomment `OAUTH_ISSUER_URL`/`OAUTH_AUDIENCE` (and `OAUTH_RESOURCE_URL`, if set) under `environment`.
5. Run `docker compose up -d` to apply the changes.

Clients authenticate with the authorization server first, then send the access token it gives them. Tokens must carry a `scope` claim if you want per-tool scopes; none are required yet.

### Requiring a shared-secret token
If there's no authorization server available, set one shared secret instead. It's simpler, but weaker: there's one token for every client, it never expires, and revoking it means changing it everywhere.

1. Generate a random token and save it in `.env`, next to `compose.yaml`:

   ```bash
   echo "AUTH_TOKEN=$(openssl rand -hex 32)" >> .env
   ```

2. In `compose.yaml`, uncomment `AUTH_TOKEN` under `environment`, or run `./setup.sh --auth token`. Otherwise the server never receives the token, and doesn't require it.
3. Run `docker compose up -d` to apply the changes.

Clients send it as `Authorization: Bearer <token>` on every request. This and OAuth are independent: setting both `AUTH_TOKEN` and `OAUTH_ISSUER_URL` uses OAuth, since it's the stronger scheme.

### Getting the bearer token from a username and password
Instead of distributing `AUTH_TOKEN` itself, give people a username and password and let them fetch it from `/login`. There's still one token behind it, shared by everyone who logs in; this only changes how they get it.

1. Pick a username and password and save them in `.env`, next to `compose.yaml`. Don't reuse these examples:

   ```bash
   cat >> .env <<'EOF'
   AUTH_USERNAME=admin
   AUTH_PASSWORD=changeme123
   EOF
   ```

2. In `compose.yaml`, check that `AUTH_USERNAME`/`AUTH_PASSWORD` are uncommented under `environment`. They are by default, unless `./setup.sh --auth` chose another type. Leave `AUTH_TOKEN` unset, unless you want it fixed across restarts instead of regenerated each time the server starts.
3. Run `docker compose up -d` to apply the changes.

Fetch the token with HTTP Basic auth:

```bash
curl -u admin:changeme123 http://<companion computer>:8000/login
```

This returns `{"token": "<the bearer token>"}`. Send that token exactly as in `Requiring a shared-secret token` above; `AUTH_USERNAME`/`AUTH_PASSWORD` themselves are never sent to `/mcp`.

### Fixing or rotating the auth token
With `AUTH_USERNAME`/`AUTH_PASSWORD` set and `AUTH_TOKEN` left unset, the token regenerates every time the container restarts, so every client has to fetch it again from `/login` afterwards. Set `AUTH_TOKEN` explicitly instead to keep it fixed across restarts, or to replace one you suspect is compromised:

1. Generate a new one:

   ```bash
   openssl rand -hex 32
   ```

2. Set `AUTH_TOKEN` to it in `.env`, next to `compose.yaml`, replacing the line if one is already there.
3. In `compose.yaml`, uncomment `AUTH_TOKEN` under `environment`, if it isn't already.
4. Run `docker compose up -d` to apply the changes.

This immediately invalidates whatever token was active before, generated or fixed; every client needs the new one, fetched again from `/login` if that's how they got it.

### Connecting an LLM client on another machine
Any MCP client can call the tools; it doesn't need to be an LLM app specifically, as `Testing telemetry` above shows with plain Python. The server listens on every interface, so from the client's own machine, connect straight to `http://<companion computer>:8000/mcp`. Without OAuth or a shared-secret token (see above), that connection is unauthenticated.

In Claude Code, run this on the client's machine:

```bash
# No authentication
claude mcp add --transport http mavlink http://<companion computer>:8000/mcp

# Shared-secret token
claude mcp add --transport http mavlink http://<companion computer>:8000/mcp --header "Authorization: Bearer <token>"

# OAuth: Claude Code discovers the authorization server from the URL and opens a browser to sign in
claude mcp add --transport http mavlink http://<companion computer>:8000/mcp
claude mcp login mavlink
```

Other LLM apps that read an `mcpServers` config (Claude Desktop, Cursor, etc.) use the same URL and, for a shared-secret token, the same header:

```json
{
  "mcpServers": {
    "mavlink": {
      "type": "http",
      "url": "http://<companion computer>:8000/mcp",
      "headers": { "Authorization": "Bearer <token>" }
    }
  }
}
```

Omit `headers` with no authentication, or with OAuth, which these apps instead handle with their own sign-in flow.

This needs the server running over HTTP, so it doesn't apply to `Using stdio` below: stdio means the client starts the server itself as a subprocess, which only works when they're on the same machine.

### Using Ethernet instead of USB
`./setup.sh --connection ethernet` does steps 1 and 3 for you. To do them by hand:

1. In `compose.yaml`, uncomment the `14550/udp` port and comment out `devices` and `group_add`, including the line under each.
2. Configure PX4 to send MAVLink to the companion computer on UDP port 14550.
3. Save the address in `.env`, or the server will keep looking for a USB device:

   ```bash
   echo 'MAVLINK_CONNECTION=udpin:0.0.0.0:14550' >> .env
   ```

4. Run `docker compose up -d` to apply the changes.

### Using a simulated drone
`compose.yaml` includes a PX4 simulator (`px4-sitl`), so you can try the tools without a flight controller. It doesn't start by default; it's in the `sim` profile.

1. Stop the server if it's already running, with `docker compose down`.
2. Start the server and the simulator together:

   ```bash
   FLIGHT_CONTROLLER_DEVICE=/dev/null MAVLINK_CONNECTION=udpin:0.0.0.0:14550 \
     docker compose --profile sim up -d --build
   ```

   These settings apply only to this command and override `.env`. `/dev/null` stands in for the USB device, which must otherwise exist for the container to start.

3. Wait about 15 seconds, then call `get_telemetry` as usual. It reports a `QUADROTOR` with a GPS fix.

To stop both, include the profile, or the simulator is left running:

```bash
docker compose --profile sim down
```

After that, `docker compose up -d` starts only the server, using the flight controller settings in `.env` again.

The simulator flies a quadcopter by default. To simulate another vehicle, set `PX4_SIM_MODEL` under `environment` for `px4-sitl` in `compose.yaml`, such as `sihsim_airplane`.

### Using stdio
An MCP client on the same machine can also start the container itself, with this command:

```bash
docker run -i --rm mavlink-mcp
```

Add `--device <device path> --group-add dialout -e MAVLINK_CONNECTION=<device path>` before `mavlink-mcp` for tools that need the flight controller.

## Project layout
| Path | Purpose |
|---|---|
| `app/server.py` | Entry point. Loads the tools and starts the server. |
| `app/mcp_instance.py` | The shared `mcp` server object that tools register with. |
| `app/flight_controller.py` | The shared MAVLink connection that tools read from. |
| `app/auth.py` | Verifies OAuth access tokens or a shared-secret token over HTTP, and the `/login` route that exchanges a username and password for one. Only used when `OAUTH_ISSUER_URL`, `AUTH_TOKEN`, or `AUTH_USERNAME`/`AUTH_PASSWORD` is set. |
| `app/tools/` | One module per tool, or per group of related tools. |
| `Dockerfile`, `compose.yaml` | Container image, and how it runs on the companion computer. |
| `setup.sh` | Sets up the project: uv, dependencies, `.env`, Docker and container images. |
| `setup-rootless-docker.sh` | Installs rootless Docker. Run by `setup.sh`. |
| `.env.example` | Template for `.env`, which `compose.yaml` and `setup.sh` read. Not used directly. |
| `pyproject.toml`, `uv.lock` | Dependencies and their pinned versions. |

## Adding a tool
### 1. Create a module in `app/tools/`
Copy `app/tools/example.py` or start from this one, `app/tools/battery.py`:

```python
from typing import Annotated

from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field

from mcp_instance import mcp


@mcp.tool(annotations=ToolAnnotations(read_only_hint=True, open_world_hint=False))
def cell_voltage(
    pack_voltage: Annotated[float, Field(description="Total pack voltage in volts")],
    cells: Annotated[int, Field(description="Number of cells in series", ge=1)],
) -> float:
    """Calculate the average voltage per cell of a battery pack."""
    if pack_voltage <= 0:
        raise ToolError("No battery voltage. Check that the battery is connected.")
    return round(pack_voltage / cells, 2)
```

- The function name becomes the tool name, and the docstring is the description the model sees.
- Type hints define the inputs. Invalid arguments are rejected before your function runs.
- Raise `ToolError` for problems the model should know about. Don't return error messages as normal results.
- Set `read_only_hint=False` on any tool that changes something, such as arming or changing modes. Hints are not a safety mechanism, so enforce limits in the tool itself.
- Use `async def` with `await` for async libraries, and plain `def` for blocking ones.
- To read from the drone, use `flight_controller` as `app/tools/telemetry.py` does. Don't open a second connection.
- Don't `print()`, because stdout carries the MCP messages. Use the `logging` module instead.

### 2. Register it
Import the module in `app/tools/__init__.py`. A tool that isn't imported here won't show up.

```python
from . import battery, example, telemetry  # noqa: F401

__all__ = ["battery", "example", "telemetry"]
```

### 3. Add any dependencies
```bash
uv add <package>
```

### 4. Try it
Call the tool directly, without a separate client:

```bash
PYTHONPATH=app uv run python - <<'PY'
import anyio
from mcp import Client
from server import mcp

async def main():
    async with Client(mcp) as client:
        result = await client.call_tool("cell_voltage", {"pack_voltage": 14.8, "cells": 4})
        print(result.content)

anyio.run(main)
PY
```

If you have Node.js installed, you can use the MCP Inspector in a browser instead:

```bash
uv run mcp dev app/server.py
```

### 5. Commit
Commit the new module and `app/tools/__init__.py`, plus `pyproject.toml` and `uv.lock` if you added a dependency.
