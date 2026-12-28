import logging
import os
import secrets

import jwt
from mcp.server.auth.provider import AccessToken
from starlette.datastructures import Headers
from starlette.responses import PlainTextResponse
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


# A fallback for setups with no authorization server: one shared secret, set here
# and given to every client out of band, instead of OAuth's per-client tokens.
AUTH_TOKEN = os.environ.get("AUTH_TOKEN")


class BearerTokenMiddleware:
    """Requires `Authorization: Bearer AUTH_TOKEN` on every request.

    Unlike `JWTVerifier`, this checks one fixed secret directly: no issuer, no
    expiry, no per-client identity. Use it only when a real authorization server
    isn't an option.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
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
