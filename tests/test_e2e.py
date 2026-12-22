"""End-to-end tests against a fake server that behaves like socialpilot-mcp:
- /mcp requires 'Authorization: Bearer <token>' (the proxy takes token.split('Bearer ')[1])
- results are JSON text with {"success": true|false, "message": ...}
- action names and argument shapes as in src/tools + src/parameters
"""

import base64
import hashlib
import json
import sys
import threading
import types
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from dify_plugin import Tool  # noqa: E402
from dify_plugin.core.utils.class_loader import load_single_subclass_from_source  # noqa: E402
from dify_plugin.entities.tool import ToolInvokeMessage  # noqa: E402
from dify_plugin.errors.tool import ToolProviderCredentialValidationError, ToolProviderOAuthError  # noqa: E402
from werkzeug import Request  # noqa: E402
from werkzeug.test import EnvironBuilder  # noqa: E402

import provider.socialpilot as prov  # noqa: E402
from provider.socialpilot import SocialPilotProvider  # noqa: E402
from tools import sp_client  # noqa: E402

TOKEN = "eyJ.fake.jwt"
API_KEY = "spk_live_ABC123"
SERVER_ACTIONS = [
    "UserInfo", "AccountList", "CreatePost", "QueuedPosts", "DeliveredPosts", "ErrorPosts", "UnscheduledPosts",
    "EmptyScheduleDays", "ViewPost", "CreateDraft", "DraftList", "ViewDraft", "GroupList", "HolidayList",
    "PageAnalytics", "ShowPageAnalytics", "getBrandContext", "ViewPostPerformance", "ShowPostPerformance",
]
CALLS: list[dict] = []
FAIL_NEXT: dict = {}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        auth = self.headers.get("Authorization") or ""
        oauth_ok = self.path == "/mcp" and auth.startswith("Bearer ") and auth.split("Bearer ")[1] == TOKEN
        key_ok = self.path == f"/{API_KEY}/mcp"  # proxy: /:apiKey/mcp -> x-auth-type apiKey
        if not (oauth_ok or key_ok):
            self.send_response(401)
            self.send_header("WWW-Authenticate", 'Bearer resource_metadata="x"')
            self.end_headers()
            return
        msg = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if "id" not in msg:
            self.send_response(202)
            self.end_headers()
            return
        method = msg["method"]
        if method == "initialize":
            res = {"protocolVersion": msg["params"]["protocolVersion"], "capabilities": {"tools": {}}, "serverInfo": {"name": "SocialPilot MCP"}}
        elif method == "tools/list":
            res = {"tools": [{"name": n, "description": n, "inputSchema": {"type": "object"}} for n in SERVER_ACTIONS]}
        else:
            CALLS.append(msg["params"])
            if FAIL_NEXT.pop("fail", False):
                body = {"success": False, "message": f"Account not found for token {TOKEN}"}
            else:
                body = {"success": True, "message": "ok", "response": {"echo": msg["params"]["arguments"]}}
            res = {"content": [{"type": "text", "text": json.dumps(body)}]}
        out = json.dumps({"jsonrpc": "2.0", "id": msg["id"], "result": res})
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        self.wfile.write(f"event: message\ndata: {out}\n\n".encode())


server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
threading.Thread(target=server.serve_forever, daemon=True).start()
HOST = f"http://127.0.0.1:{server.server_port}"
_orig_init = sp_client.SocialPilotClient.__init__


def _patched_init(self, token="", session=None, url=None, *, api_key=""):
    import requests

    s = requests.Session()
    s.trust_env = False
    # Point the real URL logic at the fake host: check the production URL first, then swap the host.
    _orig_init(self, token, s, None, api_key=api_key)
    expected = "https://mcp.socialpilot.co/mcp" if (token or "").strip() else f"https://mcp.socialpilot.co/{api_key.strip()}/mcp"
    assert self._url == expected, self._url
    self._url = self._url.replace("https://mcp.socialpilot.co", HOST)


sp_client.SocialPilotClient.__init__ = _patched_init


def run(name, params, token=TOKEN, creds=None):
    cls = load_single_subclass_from_source(
        module_name=f"tools.{name}", script_path=str(ROOT / f"tools/{name}.py"), parent_type=Tool
    )
    tool = object.__new__(cls)
    tool.response_type = ToolInvokeMessage
    tool.runtime = types.SimpleNamespace(credentials=creds if creds is not None else {"access_token": token})
    return list(tool._invoke(params))


def last():
    return CALLS[-1]


def expect_error(name, params, text, token=TOKEN):
    try:
        run(name, params, token)
    except ValueError as exc:
        assert text in str(exc), (name, str(exc))
        assert TOKEN not in str(exc), "token leaked"
        return str(exc)
    raise AssertionError(f"{name} {params} should have failed")


# ---- every tool maps onto the real action name and argument shape
run("user_info", {})
assert last() == {"name": "UserInfo", "arguments": {}}

run("list_accounts", {"platform": "facebook, linkedin_page", "group_id": "g-1", "limit": 20})
assert last() == {"name": "AccountList", "arguments": {"platform": "5,9", "multiFilter": "true", "groupId": "g-1", "limit": 20}}, last()

run("list_groups", {"q": "Marketing"})
assert last() == {"name": "GroupList", "arguments": {"q": "Marketing"}}

run("create_post", {"post_type": "text", "login_ids": "11, 22", "content": "Hello", "share_type": "schedule",
                    "schedule_time": "2026-12-24 10:00", "first_comment": "Link in bio"})
assert last() == {"name": "CreatePost", "arguments": {
    "type": "text", "text": {"postDescription": "Hello"}, "loginIds": [11, 22], "firstComment": "Link in bio",
    "scheduleDateTime": ["2026-12-24 10:00"], "shareType": 3}}, last()

run("create_post", {"post_type": "image", "login_ids": "11", "image_urls": "https://a/1.png,https://a/2.png", "share_type": "now"})
assert last()["arguments"] == {"type": "image", "image": {"images": ["https://a/1.png", "https://a/2.png"]}, "loginIds": [11], "shareType": 1}

run("create_post", {"post_type": "article", "login_ids": "11", "article_url": "https://blog/x", "content": "Read",
                    "schedule_time": "2026-12-24 10:00"})  # queue: schedule_time is dropped
assert last()["arguments"] == {"type": "article", "article": {"postUrl": "https://blog/x", "postDescription": "Read"}, "loginIds": [11], "shareType": 0}

run("create_post", {"post_type": "document", "login_ids": "9", "document_url": "https://a/r.pdf", "document_title": "Q2 Report"})
assert last()["arguments"] == {"type": "document", "document": {"documentUrl": "https://a/r.pdf", "documentTitle": "Q2 Report"}, "loginIds": [9], "shareType": 0}

run("create_draft", {"post_type": "text", "login_ids": "11", "content": "Draft me"})
assert last() == {"name": "CreateDraft", "arguments": {"type": "text", "text": {"postDescription": "Draft me"}, "loginIds": [11]}}

run("list_posts", {"status": "queued", "platform": "instagram", "group_id": "g-2", "post_type": "I", "start_date": "2026-12-01"})
assert last() == {"name": "QueuedPosts", "arguments": {"platform": "25", "startDate": "2026-12-01", "group": "g-2", "postType": "I"}}, last()
run("list_posts", {"status": "error", "account": "11,22", "group_id": "ignored-for-error", "limit": 5})
assert last() == {"name": "ErrorPosts", "arguments": {"account": "11,22", "limit": 5}}, last()
run("list_posts", {"status": "delivered"})
assert last()["name"] == "DeliveredPosts"
run("list_posts", {"status": "unscheduled"})
assert last()["name"] == "UnscheduledPosts"

run("list_drafts", {"account": 11, "platform": "threads"})
assert last() == {"name": "DraftList", "arguments": {"account": 11, "platform": 27}}

uuid = "3f2b1c4d-1111-2222-3333-444455556666"
run("get_post", {"post_id": uuid})
assert last() == {"name": "ViewPost", "arguments": {"postId": uuid}}
run("get_post", {"post_id": "d-77", "kind": "draft"})
assert last() == {"name": "ViewDraft", "arguments": {"draftId": "d-77"}}

run("empty_schedule_days", {"start_date": "2026-12-21", "end_date": "2026-12-31", "account": "11"})
assert last() == {"name": "EmptyScheduleDays", "arguments": {"startDate": "2026-12-21", "endDate": "2026-12-31", "account": "11"}}

run("holiday_list", {"start_date": "2026-12-01", "end_date": "2026-12-31", "countries": "in, us"})
assert last() == {"name": "HolidayList", "arguments": {"startDate": "2026-12-01", "endDate": "2026-12-31", "countries": "IN,US"}}

run("page_analytics", {"login_id": "11", "start_date": "2026-12-01", "end_date": "2026-12-20", "topics": "reach,audience", "content": "reels"})
assert last() == {"name": "PageAnalytics", "arguments": {"loginId": 11, "startDate": "2026-12-01", "endDate": "2026-12-20",
                                                        "reportType": "profile", "topics": ["reach", "audience"], "content": ["reels"]}}, last()

run("post_performance", {"post_id": uuid})
assert last() == {"name": "ViewPostPerformance", "arguments": {"postId": uuid}}

run("brand_context", {})
assert last() == {"name": "getBrandContext", "arguments": {"loginId": "all"}}
run("brand_context", {"login_id": "11"})
assert last()["arguments"] == {"loginId": 11}

out = run("list_actions", {})
assert out[0].message.json_object["count"] == len(SERVER_ACTIONS)
run("run_action", {"action": "showpageanalytics", "arguments": '{"loginId": 11}'})
assert last() == {"name": "ShowPageAnalytics", "arguments": {"loginId": 11}}

# result shape: JSON message + text
out = run("user_info", {})
assert out[0].message.json_object["success"] is True

# ---- local validation catches bad input before calling the server
n = len(CALLS)
expect_error("create_post", {"post_type": "text", "login_ids": "11"}, "'content' is required")
expect_error("create_post", {"post_type": "text", "content": "x"}, "'login_ids' is required")
expect_error("create_post", {"post_type": "text", "content": "x", "login_ids": "abc"}, "numeric IDs")
expect_error("create_post", {"post_type": "image", "login_ids": "1"}, "'image_urls' is required")
expect_error("create_post", {"post_type": "text", "content": "x", "login_ids": "1", "share_type": "schedule"}, "'schedule_time' is required")
expect_error("create_post", {"post_type": "text", "content": "x", "login_ids": "1", "share_type": "schedule",
                             "schedule_time": "2026-12-24T10:00:00+05:30"}, "YYYY-MM-DD HH:mm")
expect_error("create_post", {"post_type": "document", "login_ids": "1", "document_url": "u", "document_title": "x" * 59}, "58 characters")
expect_error("create_draft", {"post_type": "document", "login_ids": "1"}, "must be one of: text, image, article")
expect_error("list_accounts", {"platform": "myspace"}, "Unknown platform")
expect_error("list_accounts", {"limit": 500}, "between 1 and 100")
expect_error("get_post", {"post_id": "not-a-uuid"}, "UUID")
expect_error("empty_schedule_days", {"start_date": "2026-12-31", "end_date": "2026-12-01"}, "on or before")
expect_error("holiday_list", {"start_date": "2026-12-01", "end_date": "2026-12-31", "countries": "FR"}, "Unknown country")
expect_error("page_analytics", {"login_id": "11", "topics": "a,b,c,d,e"}, "up to 4")
expect_error("list_posts", {"status": "queued", "start_date": "21/12/2026"}, "YYYY-MM-DD")
expect_error("list_drafts", {"platform": "facebook,instagram"}, "one platform")
assert len(CALLS) == n, "validation errors must not reach the server"

# ---- server-side failures
FAIL_NEXT["fail"] = True
msg = expect_error("list_groups", {}, "Account not found")
assert "***" in msg
expect_error("run_action", {"action": "Nope"}, "no action named")
expect_error("user_info", {}, "rejected the sign-in", token="wrong")
expect_error("user_info", {}, "Not signed in", token="")

# ---- API-key sign-in (credentials_for_provider)
run("user_info", {}, creds={"socialpilot_api_key": API_KEY})
assert last() == {"name": "UserInfo", "arguments": {}}
run("list_groups", {}, creds={"socialpilot_api_key": API_KEY, "access_token": ""})
assert last()["name"] == "GroupList"
try:
    run("user_info", {}, creds={"socialpilot_api_key": "wrong-key"})
    raise AssertionError("should fail")
except ValueError as exc:
    assert "rejected the sign-in" in str(exc) and "wrong-key" not in str(exc), str(exc)
try:
    run("user_info", {}, creds={"socialpilot_api_key": "bad/key"})
    raise AssertionError("should fail")
except ValueError as exc:
    assert "malformed" in str(exc)
SocialPilotProvider()._validate_credentials({"socialpilot_api_key": API_KEY})
try:
    SocialPilotProvider()._validate_credentials({"socialpilot_api_key": "nope"})
    raise AssertionError("should fail")
except ToolProviderCredentialValidationError:
    pass

# ---- provider: credential check
SocialPilotProvider()._validate_credentials({"access_token": TOKEN})
try:
    SocialPilotProvider()._validate_credentials({"access_token": "bad"})
    raise AssertionError("should fail")
except ToolProviderCredentialValidationError:
    pass

# ---- provider: OAuth with PKCE (no 'resource' param: the server checks the JWT signature, not audience)
sysc = {"client_id": "cid", "client_secret": "csecret", "scope": ""}
redirect = "https://dify.example/console/api/oauth/plugin/x/socialpilot/socialpilot/callback"
url = SocialPilotProvider()._oauth_get_authorization_url(redirect, sysc)
q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
assert url.startswith("https://secure.socialpilot.co/oauth2/authorize?")
assert q["scope"] == "openid email" and q["code_challenge_method"] == "S256" and "resource" not in q
verifier = prov.code_verifier("csecret", q["state"])
assert base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode() == q["code_challenge"]

seen: dict = {}


class Resp:
    def __init__(self, code, body):
        self.status_code, self._body = code, body

    def json(self):
        return self._body


def fake_post(url, data=None, auth=None, **kw):
    seen.update(url=url, data=data, auth=auth)
    if data["grant_type"] == "authorization_code":
        return Resp(200, {"access_token": "AT1", "id_token": "ID1", "refresh_token": "RT1", "expires_in": 3600})
    return Resp(200, {"access_token": "AT2", "expires_in": 3600})


req = Request(EnvironBuilder(query_string={"code": "abc", "state": q["state"]}).get_environ())
with mock.patch.object(prov.requests, "post", fake_post):
    creds = SocialPilotProvider()._oauth_get_credentials(redirect, sysc, req)
    assert seen["url"] == "https://secure.socialpilot.co/oauth2/token" and seen["auth"] == ("cid", "csecret")
    assert seen["data"]["code_verifier"] == verifier and "resource" not in seen["data"]
    assert creds.credentials == {"access_token": "AT1", "refresh_token": "RT1"}
    refreshed = SocialPilotProvider()._oauth_refresh_credentials(redirect, sysc, creds.credentials)
    assert refreshed.credentials == {"access_token": "AT2", "refresh_token": "RT1"}
denied = Request(EnvironBuilder(query_string={"error": "access_denied"}).get_environ())
try:
    SocialPilotProvider()._oauth_get_credentials(redirect, sysc, denied)
    raise AssertionError("should fail")
except ToolProviderOAuthError:
    pass

print(f"ALL PASSED ({len(CALLS)} server calls)")
