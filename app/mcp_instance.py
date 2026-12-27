from mcp.server import MCPServer

# Shared server instance. Tool modules under `tools/` import `mcp` from here
# and register themselves with the `@mcp.tool()` decorator.
mcp = MCPServer(
    "mavlink-mcp-server",
    version="0.1.0",
    instructions="Tools for querying telemetry from a drone over MAVLink.",
)
