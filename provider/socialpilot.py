"""SocialPilot tool provider. Two ways to sign in, like other Dify social plugins:
- API key: the user pastes the key from SocialPilot > Profile > Security (checked by _validate_credentials).
- OAuth 2.0 authorization code flow with PKCE (S256), below.

Endpoints come from SocialPilot's published OAuth metadata
(https://mcp.socialpilot.co/.well-known/oauth-authorization-server).

PKCE without server-side storage: a Dify plugin keeps no state between building the
authorization URL and handling the callback. So the code_verifier is derived from the
random ``state`` with an HMAC keyed by the OAuth client secret. Only someone holding the
client secret can recompute it, and every authorization gets a fresh state and verifier.
"""

import base64
import hashlib
import hmac
import secrets
import time
import urllib.parse
from collections.abc import Mapping
from typing import Any

import requests
from dify_plugin import ToolProvider
from dify_plugin.entities.oauth import ToolOAuthCredentials
from dify_plugin.errors.tool import ToolProviderCredentialValidationError, ToolProviderOAuthError
from werkzeug import Request

from tools.sp_client import SocialPilotAuthError, SocialPilotClient, SocialPilotError

AUTHORIZE_URL = "https://secure.socialpilot.co/oauth2/authorize"
TOKEN_URL = "https://secure.socialpilot.co/oauth2/token"
DEFAULT_SCOPES = "openid email"
TIMEOUT = 20


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _client(system_credentials: Mapping[str, Any]) -> tuple[str, str]:
    client_id = str(system_credentials.get("client_id") or "").strip()
    client_secret = str(system_credentials.get("client_secret") or "").strip()
    if not client_id or not client_secret:
        raise ToolProviderOAuthError("The SocialPilot OAuth client ID and client secret must both be set.")
    return client_id, client_secret


def code_verifier(client_secret: str, state: str) -> str:
    # 32-byte HMAC -> 43 base64url chars, within PKCE's 43-128 range.
    return _b64url(hmac.new(client_secret.encode(), f"pkce:{state}".encode(), hashlib.sha256).digest())


def code_challenge(verifier: str) -> str:
    return _b64url(hashlib.sha256(verifier.encode("ascii")).digest())


def _scopes(system_credentials: Mapping[str, Any]) -> str:
    return str(system_credentials.get("scope") or "").strip() or DEFAULT_SCOPES


def _token_request(client_id: str, client_secret: str, data: dict[str, str]) -> dict[str, Any]:
    try:
        resp = requests.post(
            TOKEN_URL,
            data=data,
            auth=(client_id, client_secret),  # client_secret_basic
            headers={"Accept": "application/json"},
            timeout=TIMEOUT,
        )
    except requests.RequestException:
        raise ToolProviderOAuthError("Could not reach SocialPilot's sign-in service.") from None
    try:
        body = resp.json()
    except ValueError:
        body = {}
    if resp.status_code >= 400 or "access_token" not in body:
        reason = body.get("error_description") or body.get("error") or f"HTTP {resp.status_code}"
        raise ToolProviderOAuthError(f"SocialPilot sign-in failed: {reason}")
    return body


def _to_credentials(body: dict[str, Any], previous_refresh: str | None = None) -> ToolOAuthCredentials:
    refresh = body.get("refresh_token") or previous_refresh or ""
    expires_in = int(body.get("expires_in") or 3600)
    return ToolOAuthCredentials(
        credentials={"access_token": body["access_token"], "refresh_token": refresh},
        expires_at=int(time.time()) + expires_in,
    )


class SocialPilotProvider(ToolProvider):
    def _oauth_get_authorization_url(self, redirect_uri: str, system_credentials: Mapping[str, Any]) -> str:
        client_id, client_secret = _client(system_credentials)
        state = secrets.token_urlsafe(32)
        params = {
            "response_type": "code",
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "scope": _scopes(system_credentials),
            "state": state,
            "code_challenge": code_challenge(code_verifier(client_secret, state)),
            "code_challenge_method": "S256",
        }
        return f"{AUTHORIZE_URL}?{urllib.parse.urlencode(params)}"

    def _oauth_get_credentials(
        self, redirect_uri: str, system_credentials: Mapping[str, Any], request: Request
    ) -> ToolOAuthCredentials:
        error = request.args.get("error")
        if error:
            raise ToolProviderOAuthError(
                f"SocialPilot authorization was not granted: {request.args.get('error_description') or error}"
            )
        code = request.args.get("code")
        state = request.args.get("state")
        if not code or not state:
            raise ToolProviderOAuthError("SocialPilot did not return an authorization code.")
        client_id, client_secret = _client(system_credentials)
        body = _token_request(
            client_id,
            client_secret,
            {
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": redirect_uri,
                "client_id": client_id,
                "code_verifier": code_verifier(client_secret, state),
            },
        )
        return _to_credentials(body)

    def _oauth_refresh_credentials(
        self, redirect_uri: str, system_credentials: Mapping[str, Any], credentials: Mapping[str, Any]
    ) -> ToolOAuthCredentials:
        refresh_token = str(credentials.get("refresh_token") or "")
        if not refresh_token:
            raise ToolProviderOAuthError("No SocialPilot refresh token stored. Please authorize again.")
        client_id, client_secret = _client(system_credentials)
        body = _token_request(
            client_id,
            client_secret,
            {"grant_type": "refresh_token", "refresh_token": refresh_token, "client_id": client_id},
        )
        # SocialPilot (Cognito) does not rotate refresh tokens, so keep the stored one if none is returned.
        return _to_credentials(body, previous_refresh=refresh_token)

    def _validate_credentials(self, credentials: dict[str, Any]) -> None:
        try:
            if not SocialPilotClient.from_credentials(credentials).list_tools():
                raise ToolProviderCredentialValidationError("SocialPilot returned no actions for this account.")
        except SocialPilotAuthError as exc:
            raise ToolProviderCredentialValidationError(str(exc)) from None
        except SocialPilotError as exc:
            raise ToolProviderCredentialValidationError(f"Could not verify the SocialPilot sign-in: {exc}") from None
