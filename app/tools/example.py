"""Template for a new tool module.

Copy this file, rename it, and replace `ping` with your own `@mcp.tool()`
function(s). Add the new module's name to the import list in
`tools/__init__.py` so it gets registered.
"""

from mcp.types import ToolAnnotations

from mcp_instance import mcp

PING_ANNOTATIONS = ToolAnnotations(
    read_only_hint=True,
    destructive_hint=False,
    idempotent_hint=True,
    open_world_hint=False,
)


@mcp.tool(annotations=PING_ANNOTATIONS)
def ping() -> str:
    """Check that the MCP server is up and responding."""
    return "pong"
