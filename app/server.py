import os

import tools  # noqa: F401  (imported for the side effect of registering tools)
from flight_controller import flight_controller
from mcp_instance import mcp

if __name__ == "__main__":
    # Start now, so slow messages have arrived by the first tool call
    flight_controller.start()

    if os.environ.get("MCP_TRANSPORT") == "http":
        # Listen on all interfaces so Docker can forward the port. There is no
        # authentication, so compose.yaml limits which hosts can reach it.
        mcp.run(transport="streamable-http", host="0.0.0.0", port=8000)
    else:
        mcp.run()
