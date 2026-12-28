import os

from mcp.server import MCPServer
from mcp.server.auth.settings import AuthSettings
from pydantic import AnyHttpUrl

from auth import AUTH_PASSWORD, AUTH_USERNAME, OAUTH_ISSUER_URL, JWTVerifier, login

# Only used over the "http" transport, and only once OAUTH_ISSUER_URL is set. Over
# stdio, and with it unset, the server stays unauthenticated as before.
auth_settings = None
token_verifier = None
if OAUTH_ISSUER_URL:
    token_verifier = JWTVerifier()
    auth_settings = AuthSettings(
        issuer_url=AnyHttpUrl(OAUTH_ISSUER_URL),
        resource_server_url=AnyHttpUrl(os.environ.get("OAUTH_RESOURCE_URL", "http://localhost:8000")),
        # JWTVerifier already checks `aud` against OAUTH_AUDIENCE itself.
        validate_token_resource=False,
    )

# Shared server instance. Tool modules under `tools/` import `mcp` from here
# and register themselves with the `@mcp.tool()` decorator.
mcp = MCPServer(
    "mavlink-mcp-server",
    version="0.1.0",
    instructions="Tools for querying telemetry from a drone over MAVLink.",
    token_verifier=token_verifier,
    auth=auth_settings,
)

# Lets a person fetch AUTH_TOKEN with a username and password instead of
# needing it given to them directly. Unauthenticated by MCPServer's own auth,
# since it does its own check; BearerTokenMiddleware exempts it the same way.
if AUTH_USERNAME and AUTH_PASSWORD:
    mcp.custom_route("/login", methods=["GET"])(login)
