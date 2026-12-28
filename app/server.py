import os

import tools  # noqa: F401  (imported for the side effect of registering tools)
from auth import AUTH_TOKEN, BearerTokenMiddleware
from flight_controller import flight_controller
from mcp_instance import auth_settings, mcp

# A session closes after this long with no requests on it. The client's next
# request then starts a new one; it doesn't need to reauthenticate separately,
# since that happens per-request, not per-session.
SESSION_IDLE_TIMEOUT_S = 15 * 60

if __name__ == "__main__":
    # Start now, so slow messages have arrived by the first tool call
    flight_controller.start()

    if os.environ.get("MCP_TRANSPORT") == "http":
        # Listen on all interfaces so Docker can forward the port.
        if AUTH_TOKEN and not auth_settings:
            # No authorization server configured: check one shared secret ourselves
            # instead of going through MCPServer's OAuth-oriented auth settings.
            import uvicorn

            app = BearerTokenMiddleware(
                mcp.streamable_http_app(host="0.0.0.0", session_idle_timeout=SESSION_IDLE_TIMEOUT_S)
            )
            uvicorn.run(app, host="0.0.0.0", port=8000)
        else:
            # With neither AUTH_TOKEN nor OAuth configured, there is no
            # authentication, so compose.yaml limits which hosts can reach it.
            mcp.run(
                transport="streamable-http",
                host="0.0.0.0",
                port=8000,
                session_idle_timeout=SESSION_IDLE_TIMEOUT_S,
            )
    else:
        mcp.run()
