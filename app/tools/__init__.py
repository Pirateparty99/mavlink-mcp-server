# Each tool module registers itself with `mcp.tool()` on import. Import every
# tool module here so that importing this package registers all of them.
from . import example, telemetry  # noqa: F401

__all__ = ["example", "telemetry"]
