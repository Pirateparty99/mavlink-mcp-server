# mavlink-mcp-server
This project is used to create an MCP server that will run on a companion computer attached to a drone. The MCP server will expose tools that can initially get basic telemetry from a drone using Mavlink queries.

## Setup
1. Install [uv](https://docs.astral.sh/uv/getting-started/installation/), then open a new terminal so it's on your `PATH`:

   ```bash
   curl -LsSf https://astral.sh/uv/install.sh | sh
   ```

2. Clone this repo and run the setup script from it:

   ```bash
   ./setup.sh
   ```

On Debian-based systems, this first installs any missing OS packages needed to build pymavlink, which may ask for your `sudo` password. It then installs the dependencies pinned in `uv.lock` into `.venv/`. It needs internet access the first time.

## Running
```bash
uv run python app/server.py
```

The server communicates over stdio, so it prints nothing and waits for an MCP client to connect. Add `--no-sync` after `uv run` when running offline.

## Project layout
| Path | Purpose |
|---|---|
| `app/server.py` | Entry point. Loads the tools and starts the server. |
| `app/mcp_instance.py` | The shared `mcp` server object that tools register with. |
| `app/tools/` | One module per tool, or per group of related tools. |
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
- Don't `print()`, because stdout carries the MCP messages. Use the `logging` module instead.

### 2. Register it
Import the module in `app/tools/__init__.py`. A tool that isn't imported here won't show up.

```python
from . import battery, example  # noqa: F401

__all__ = ["battery", "example"]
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
