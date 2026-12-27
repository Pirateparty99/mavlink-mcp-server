# mavlink-mcp-server
This project is used to create an MCP server that will run on a companion computer attached to a drone. The MCP server will expose tools that can initially get basic telemetry from a drone using Mavlink queries.

## Setup
Install [uv](https://docs.astral.sh/uv/getting-started/installation/), then run:

```bash
./setup.sh
```

This installs the dependencies pinned in `uv.lock` into `.venv/`. It needs internet access the first time.

## Running
```bash
uv run python app/server.py
```

The server communicates over stdio, so it prints nothing and waits for an MCP client to connect. Add `--no-sync` after `uv run` when running offline.

## Adding dependencies
```bash
uv add <package>
```

Commit the updated `pyproject.toml` and `uv.lock`.

## Adding tools
Copy `app/tools/example.py`, then import the new module in `app/tools/__init__.py`.
