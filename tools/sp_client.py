"""Small client for the SocialPilot MCP server (Streamable HTTP transport).

SocialPilot's MCP server accepts two kinds of sign-in:
- OAuth 2.0 (authorization code + PKCE): POST https://mcp.socialpilot.co/mcp with
  ``Authorization: Bearer <access token>``.
- API key (SocialPilot > profile > Security > API Key): POST https://mcp.socialpilot.co/<api key>/mcp. This module speaks just enough JSON-RPC to
initialize a session, list the server's actions and call one of them.
"""

from __future__ import annotations

import itertools
import json
from typing import Any

import requests

MCP_HOST = "https://mcp.socialpilot.co"
MCP_URL = f"{MCP_HOST}/mcp"
PROTOCOL_VERSION = "2025-06-18"
CLIENT_INFO = {"name": "dify-socialpilot-plugin", "version": "0.0.1"}
TIMEOUT = (10, 90)


class SocialPilotError(Exception):
    """Raised for any failure talking to SocialPilot. Never contains the access token."""


class SocialPilotAuthError(SocialPilotError):
    """Raised when SocialPilot rejects the access token."""


class SocialPilotClient:
    def __init__(
        self,
        access_token: str = "",
        session: requests.Session | None = None,
        url: str | None = None,
        *,
        api_key: str = "",
    ):
        access_token = (access_token or "").strip()
        api_key = (api_key or "").strip()
        if access_token:
            self._secret = access_token
            self._bearer = access_token
            self._url = url or MCP_URL
        elif api_key:
            if not all(ch.isalnum() or ch in "-_." for ch in api_key):
                raise SocialPilotAuthError("The SocialPilot API key looks malformed. Copy it again from Profile > Security.")
            self._secret = api_key
            self._bearer = None
            # The server reads the key from the first path segment: /<api key>/mcp
            self._url = url or f"{MCP_HOST}/{api_key}/mcp"
        else:
            raise SocialPilotAuthError(
                "Not signed in to SocialPilot. Authorize the plugin with OAuth or add an API key in Dify."
            )
        self._http = session or requests.Session()
        self._ids = itertools.count(1)
        self._session_id: str | None = None
        self._protocol = PROTOCOL_VERSION
        self._initialized = False
        self._tools: list[dict[str, Any]] | None = None

    @classmethod
    def from_credentials(cls, credentials: Any) -> "SocialPilotClient":
        """Use the OAuth access token when Dify has one, otherwise the API key."""
        creds = credentials or {}
        return cls(creds.get("access_token", ""), api_key=creds.get("socialpilot_api_key", ""))

    # ------------------------------------------------------------------ helpers
    def _scrub(self, text: str) -> str:
        return text.replace(self._secret, "***") if self._secret else text

    def _headers(self) -> dict[str, str]:
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        }
        if self._bearer:
            headers["Authorization"] = f"Bearer {self._bearer}"
        if self._session_id:
            headers["Mcp-Session-Id"] = self._session_id
        if self._initialized:
            headers["MCP-Protocol-Version"] = self._protocol
        return headers

    @staticmethod
    def _parse_sse(body: str, want_id: int | None) -> dict[str, Any] | None:
        messages: list[dict[str, Any]] = []
        data_lines: list[str] = []
        for line in body.splitlines() + [""]:
            if line.startswith("data:"):
                data_lines.append(line[5:].lstrip())
            elif line == "" and data_lines:
                try:
                    messages.append(json.loads("\n".join(data_lines)))
                except json.JSONDecodeError:
                    pass
                data_lines = []
        for msg in messages:
            if want_id is None or msg.get("id") == want_id:
                return msg
        return messages[-1] if messages else None

    def _post(self, payload: dict[str, Any]) -> dict[str, Any] | None:
        try:
            resp = self._http.post(self._url, json=payload, headers=self._headers(), timeout=TIMEOUT)
        except requests.RequestException as exc:
            raise SocialPilotError(self._scrub(f"Could not reach SocialPilot: {exc}")) from None

        if resp.status_code in (401, 403):
            raise SocialPilotAuthError(
                "SocialPilot rejected the sign-in (HTTP %d). Re-authorize the plugin or check the API key in Dify."
                % resp.status_code
            )
        if resp.status_code == 404 and self._session_id:
            raise SocialPilotError("The SocialPilot session expired. Please run the tool again.")
        if resp.status_code >= 400:
            raise SocialPilotError(
                self._scrub(f"SocialPilot returned HTTP {resp.status_code}: {resp.text[:500]}")
            )

        session_id = resp.headers.get("Mcp-Session-Id") or resp.headers.get("mcp-session-id")
        if session_id:
            self._session_id = session_id

        if "id" not in payload or resp.status_code == 202 or not resp.text.strip():
            return None

        content_type = resp.headers.get("Content-Type", "")
        if "text/event-stream" in content_type:
            message = self._parse_sse(resp.text, payload.get("id"))
        else:
            try:
                message = resp.json()
            except ValueError:
                raise SocialPilotError("SocialPilot sent a response that is not JSON.") from None
        if message is None:
            raise SocialPilotError("SocialPilot sent an empty response.")
        if "error" in message:
            err = message["error"] or {}
            raise SocialPilotError(self._scrub(f"SocialPilot error: {err.get('message', err)}"))
        return message.get("result", {})

    def _request(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        payload: dict[str, Any] = {"jsonrpc": "2.0", "id": next(self._ids), "method": method}
        if params is not None:
            payload["params"] = params
        return self._post(payload) or {}

    # ------------------------------------------------------------------ public
    def initialize(self) -> dict[str, Any]:
        if self._initialized:
            return {}
        result = self._request(
            "initialize",
            {"protocolVersion": PROTOCOL_VERSION, "capabilities": {}, "clientInfo": CLIENT_INFO},
        )
        self._protocol = result.get("protocolVersion") or PROTOCOL_VERSION
        self._initialized = True
        self._post({"jsonrpc": "2.0", "method": "notifications/initialized"})
        return result

    def list_tools(self) -> list[dict[str, Any]]:
        if self._tools is None:
            self.initialize()
            tools: list[dict[str, Any]] = []
            cursor = None
            for _ in range(20):
                result = self._request("tools/list", {"cursor": cursor} if cursor else {})
                tools.extend(result.get("tools", []))
                cursor = result.get("nextCursor")
                if not cursor:
                    break
            self._tools = tools
        return self._tools

    def find_tool(self, name: str) -> dict[str, Any] | None:
        wanted = _norm(name)
        for tool in self.list_tools():
            if _norm(tool.get("name", "")) == wanted:
                return tool
        return None

    def call_tool(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        tool = self.find_tool(name)
        if tool is None:
            available = ", ".join(sorted(t.get("name", "") for t in self.list_tools()))
            raise SocialPilotError(f"SocialPilot has no action named '{name}'. Available: {available}")
        result = self._request("tools/call", {"name": tool["name"], "arguments": arguments})
        if result.get("isError"):
            raise SocialPilotError(self._scrub("SocialPilot reported an error: " + result_text(result)))
        # The server's controllers report failures inside a normal result: {"success": false, "message": ...}
        data = result_data(result)
        if isinstance(data, dict) and data.get("success") is False:
            raise SocialPilotError(self._scrub(f"SocialPilot: {data.get('message') or 'the request failed'}"))
        return result


# ---------------------------------------------------------------------- utils
def _norm(name: str) -> str:
    return "".join(ch for ch in name.lower() if ch.isalnum())


def result_text(result: dict[str, Any]) -> str:
    parts = [c.get("text", "") for c in result.get("content", []) if c.get("type") == "text"]
    return "\n".join(p for p in parts if p).strip()


def result_data(result: dict[str, Any]) -> Any:
    """Best structured form of a tools/call result: structuredContent, else JSON text, else None."""
    if isinstance(result.get("structuredContent"), (dict, list)):
        return result["structuredContent"]
    text = result_text(result)
    if text:
        try:
            return json.loads(text)
        except ValueError:
            return None
    return None


def split_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, (list, tuple)):
        return [str(v).strip() for v in value if str(v).strip()]
    return [part.strip() for part in str(value).replace("\n", ",").split(",") if part.strip()]


def parse_json_object(value: Any, field: str) -> dict[str, Any]:
    if value in (None, ""):
        return {}
    if isinstance(value, dict):
        return value
    try:
        parsed = json.loads(value)
    except ValueError:
        raise SocialPilotError(f"'{field}' must be a JSON object, for example {{\"key\": \"value\"}}.") from None
    if not isinstance(parsed, dict):
        raise SocialPilotError(f"'{field}' must be a JSON object.")
    return parsed


# Platform IDs, from the server's config/platforms.config.js.
PLATFORMS: dict[str, int] = {
    "twitter": 1,
    "linkedin_profile": 3,
    "facebook": 5,
    "linkedin_page": 9,
    "pinterest": 14,
    "instagram_personal": 15,
    "gbp": 21,
    "tiktok": 24,
    "instagram": 25,
    "youtube": 26,
    "threads": 27,
    "bluesky": 52,
}


def id_list(value: Any, field: str) -> list[int]:
    """'12, 34' or [12, '34'] -> [12, 34]. Raises on anything non-numeric."""
    out: list[int] = []
    for part in split_list(value):
        if not part.isdigit():
            raise SocialPilotError(f"'{field}' must be numeric IDs separated by commas, got '{part}'.")
        out.append(int(part))
    return out


def id_string(value: Any, field: str) -> str | None:
    """Server 'idList' filters: one ID or comma-separated IDs, sent as '12,34'."""
    ids = id_list(value, field)
    return ",".join(str(i) for i in ids) if ids else None


def platform_ids(value: Any) -> str | None:
    """Accept platform names (facebook, linkedin_page...) or numeric IDs; return '5,9'."""
    ids: list[str] = []
    for part in split_list(value):
        key = part.lower().replace(" ", "_").replace("-", "_")
        if part.isdigit():
            ids.append(part)
        elif key in PLATFORMS:
            ids.append(str(PLATFORMS[key]))
        else:
            raise SocialPilotError(f"Unknown platform '{part}'. Use one of: {', '.join(PLATFORMS)}.")
    return ",".join(ids) if ids else None


def compact(d: dict[str, Any]) -> dict[str, Any]:
    """Drop empty values, so server-side defaults apply."""
    return {k: v for k, v in d.items() if v not in (None, "", [], {})}


def to_int(value: Any, field: str) -> int | None:
    if value in (None, ""):
        return None
    try:
        return int(float(value))
    except (TypeError, ValueError):
        raise SocialPilotError(f"'{field}' must be a number.") from None


def check_date(value: Any, field: str) -> str | None:
    """Validate an optional YYYY-MM-DD date and return it unchanged."""
    if value in (None, ""):
        return None
    text = str(value).strip()
    try:
        import datetime as _dt

        _dt.date.fromisoformat(text)
    except ValueError:
        raise SocialPilotError(f"'{field}' must be a date in YYYY-MM-DD format, got '{text}'.") from None
    if len(text) != 10:
        raise SocialPilotError(f"'{field}' must be a date in YYYY-MM-DD format, got '{text}'.")
    return text
