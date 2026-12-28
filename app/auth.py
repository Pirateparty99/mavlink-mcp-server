import base64
import binascii
import logging
import os
import secrets

import jwt
from mcp.server.auth.provider import AccessToken
from starlette.datastructures import Headers
from starlette.requests import Request
from starlette.responses import JSONResponse, PlainTextResponse, Response
from starlette.types import ASGIApp, Receive, Scope, Send

logger = logging.getLogger(__name__)

# The authorization server that issues access tokens for this MCP server, e.g. an
# Auth0 tenant or Keycloak realm URL. Setting this enables authentication; leaving
# it unset keeps the server open, as before.
OAUTH_ISSUER_URL = os.environ.get("OAUTH_ISSUER_URL")

# The audience every access token must be issued for. Register this MCP server as
# an API with that name in the authorization server.
OAUTH_AUDIENCE = os.environ.get("OAUTH_AUDIENCE")

# Cached across requests: it fetches the signing keys lazily and refetches them
# when a token names a key it hasn't seen.
_jwks_client = jwt.PyJWKClient(f"{OAUTH_ISSUER_URL.rstrip('/')}/.well-known/jwks.json") if OAUTH_ISSUER_URL else None


class JWTVerifier:
    """Verifies that a bearer token is a JWT signed by `OAUTH_ISSUER_URL` for `OAUTH_AUDIENCE`.

    This only checks tokens; it does not issue them. Pair it with an existing
    authorization server rather than running one here.
    """

    async def verify_token(self, token: str) -> AccessToken | None:
        try:
            signing_key = _jwks_client.get_signing_key_from_jwt(token)
            claims = jwt.decode(
                token,
                signing_key.key,
                algorithms=["RS256"],
                audience=OAUTH_AUDIENCE,
                issuer=OAUTH_ISSUER_URL,
            )
        except jwt.PyJWTError as e:
            logger.warning("Rejected bearer token: %s", e)
            return None

        return AccessToken(
            token=token,
            client_id=claims.get("azp") or claims.get("client_id") or claims["sub"],
            scopes=claims.get("scope", "").split(),
            expires_at=claims.get("exp"),
            subject=claims.get("sub"),
            claims=claims,
        )


# A username and password that exchange for AUTH_TOKEN at /login, for people
# instead of machines. Leave unset to distribute AUTH_TOKEN directly instead.
AUTH_USERNAME = os.environ.get("AUTH_USERNAME")
AUTH_PASSWORD = os.environ.get("AUTH_PASSWORD")

# A fallback for setups with no authorization server: one shared secret, given to
# every client instead of OAuth's per-client tokens. With AUTH_USERNAME and
# AUTH_PASSWORD set and this unset, the server makes up its own random one, good
# until the process restarts, instead of one you must generate and distribute.
AUTH_TOKEN = os.environ.get("AUTH_TOKEN") or (
    secrets.token_hex(32) if AUTH_USERNAME and AUTH_PASSWORD else None
)

LOGIN_PATH = "/login"


class BearerTokenMiddleware:
    """Requires `Authorization: Bearer AUTH_TOKEN` on every request but `/login`.

    Unlike `JWTVerifier`, this checks one fixed secret directly: no issuer, no
    expiry, no per-client identity. Use it only when a real authorization server
    isn't an option.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["path"] == LOGIN_PATH:
            await self.app(scope, receive, send)
            return

        authorization = Headers(scope=scope).get("authorization", "")
        scheme, _, token = authorization.partition(" ")
        if scheme.lower() != "bearer" or not secrets.compare_digest(token, AUTH_TOKEN):
            response = PlainTextResponse(
                "Unauthorized", status_code=401, headers={"WWW-Authenticate": "Bearer"}
            )
            await response(scope, receive, send)
            return

        await self.app(scope, receive, send)


async def login(request: Request) -> Response:
    """Exchanges HTTP Basic credentials (AUTH_USERNAME/AUTH_PASSWORD) for AUTH_TOKEN.

    Only registered, by `mcp_instance.py`, when both are set. A human-friendly
    alternative to handing out AUTH_TOKEN itself: give clients a username and
    password instead, and let them fetch the token here.
    """
    scheme, _, encoded = request.headers.get("authorization", "").partition(" ")
    try:
        username, _, password = base64.b64decode(encoded).decode().partition(":")
    except (binascii.Error, UnicodeDecodeError):
        username, password = "", ""

    if (
        scheme.lower() != "basic"
        or not secrets.compare_digest(username, AUTH_USERNAME)
        or not secrets.compare_digest(password, AUTH_PASSWORD)
    ):
        return Response("Unauthorized", status_code=401, headers={"WWW-Authenticate": "Basic"})

    return JSONResponse({"token": AUTH_TOKEN})
