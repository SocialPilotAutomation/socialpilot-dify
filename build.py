"""Generate the tool/provider/manifest files from one spec, then package the .difypkg.

Edit the PUBLISHER block below, then run:  python3 build.py
The package is written next to this folder as <author>-socialpilot-<version>.difypkg.
"""

import datetime as dt
import fnmatch
import os
import textwrap
import zipfile
from pathlib import Path

import yaml

# ---------------------------------------------------------------- PUBLISHER
AUTHOR = "socialpilotautomation"  # GitHub org SocialPilotAutomation (lowercase, like other Dify plugins)
CONTACT = "sankalp.uprit@group.one"  # monitored email for Marketplace reviewers
REPO = "https://github.com/SocialPilotAutomation/socialpilot-dify"  # public source repo
VERSION = "0.0.1"
# --------------------------------------------------------------------------

ROOT = Path(__file__).resolve().parent
NAME = "socialpilot"


def i18n(en, zh=None):
    return {"en_US": en, "zh_Hans": zh or en}


def param(name, label, kind="string", required=False, llm=None, human=None, form="llm", **extra):
    p = {
        "name": name,
        "type": kind,
        "required": required,
        "label": i18n(label),
        "human_description": i18n(human or llm or label),
        "llm_description": llm or human or label,
        "form": form,
    }
    p.update(extra)
    return p


PLATFORM_HELP = ("Optional platform filter: names or IDs, comma-separated. Names: twitter, linkedin_profile, facebook, "
                 "linkedin_page, pinterest, instagram_personal, gbp, tiktok, instagram, youtube, threads, bluesky.")
LOGIN_IDS = param("login_ids", "Account login IDs", required=True,
                  human="Comma-separated loginIds of the accounts, e.g. 12345,67890.",
                  llm="Comma-separated numeric loginIds of the target accounts, from list_accounts.")
POST_TYPE_OPTS = lambda types: [{"value": v, "label": i18n(l)} for v, l in types]
def date_param(name, label, required=False, what="date"):
    return param(name, label, required=required, llm=f"{what} in YYYY-MM-DD format.")
PAGE = param("page", "Page", kind="number", llm="Optional page number, starting at 1.")
LIMIT = lambda default: param("limit", "Limit", kind="number", llm=f"Optional number of results per page (server default {default}).")
SEARCH = lambda what: param("q", "Search", llm=f"Optional search text matched against the {what}.")

COMMON_POST_FIELDS = [
    param("content", "Text / caption", llm="The post text (required for text posts; optional caption for image, article and document posts)."),
    param("image_urls", "Image URLs", llm="For image posts: comma-separated public image URLs. SocialPilot downloads them."),
    param("article_url", "Article URL", llm="For article posts: the link to share."),
]
FIRST_COMMENT = param("first_comment", "First comment",
                      llm="Optional comment posted under the post after it publishes (Facebook Page, LinkedIn, Instagram Business). Max 2200 characters.")

POST_BODY_PY = '''
    def build_post(self, p: dict[str, Any], allowed: tuple[str, ...]) -> dict[str, Any]:
        kind = str(p.get("post_type") or "text").lower()
        if kind not in allowed:
            raise SocialPilotError(f"'post_type' must be one of: {', '.join(allowed)}.")
        login_ids = id_list(p.get("login_ids"), "login_ids")
        if not login_ids:
            raise SocialPilotError("'login_ids' is required. Use List Accounts to find them.")
        caption = (p.get("content") or "").strip() or None
        if kind == "text":
            if not caption:
                raise SocialPilotError("'content' is required for text posts.")
            body = {"postDescription": caption}
        elif kind == "image":
            images = split_list(p.get("image_urls"))
            if not images:
                raise SocialPilotError("'image_urls' is required for image posts.")
            body = compact({"images": images, "postDescription": caption})
        elif kind == "article":
            url = (p.get("article_url") or "").strip()
            if not url:
                raise SocialPilotError("'article_url' is required for article posts.")
            body = compact({"postUrl": url, "postDescription": caption})
        else:  # document
            url = (p.get("document_url") or "").strip()
            title = (p.get("document_title") or "").strip()
            if not url or not title:
                raise SocialPilotError("'document_url' and 'document_title' are required for document posts.")
            if len(title) > 58:
                raise SocialPilotError("'document_title' must be 58 characters or fewer.")
            body = compact({"documentUrl": url, "documentTitle": title, "postDescription": caption})
        args = {"type": kind, kind: body, "loginIds": login_ids}
        comment = (p.get("first_comment") or "").strip()
        if comment:
            if len(comment) > 2200:
                raise SocialPilotError("'first_comment' must be 2200 characters or fewer.")
            args["firstComment"] = comment
        times = split_list(p.get("schedule_time"))
        for t in times:
            if not SCHEDULE_RE.match(t):
                raise SocialPilotError(f"'schedule_time' must be 'YYYY-MM-DD HH:mm', got '{t}'.")
        if times:
            args["scheduleDateTime"] = times
        return args
'''

TOOLS = [
    dict(name="user_info", cls="UserInfoTool", label="User Info",
         desc="Returns the signed-in SocialPilot user's information, like id, email and username.",
         params=[], body='    action = "UserInfo"\n'),
    dict(name="list_accounts", cls="ListAccountsTool", label="List Accounts",
         desc="Lists the social media accounts connected to the SocialPilot workspace, with their loginIds. Paginated; filter by username, group, client, team member or platform.",
         params=[SEARCH("account username"), param("platform", "Platform", llm=PLATFORM_HELP),
                 param("group_id", "Group ID", llm="Optional group UUID from list_groups."),
                 param("client_id", "Client ID", kind="number", llm="Optional numeric client id (companyId)."),
                 param("team", "Team member IDs", llm="Optional comma-separated team member ids (companyId)."),
                 PAGE, LIMIT(50)],
         body='''    action = "AccountList"

    def arguments(self, p: dict[str, Any]) -> dict[str, Any]:
        platform = platform_ids(p.get("platform"))
        limit = to_int(p.get("limit"), "limit")
        if limit is not None and not 1 <= limit <= 100:
            raise SocialPilotError("'limit' must be between 1 and 100.")
        return compact({
            "q": p.get("q"), "platform": platform, "multiFilter": "true" if platform else None,
            "groupId": p.get("group_id"), "clientId": to_int(p.get("client_id"), "client_id"),
            "team": id_string(p.get("team"), "team"),
            "page": to_int(p.get("page"), "page"), "limit": limit,
        })
'''),
    dict(name="list_groups", cls="ListGroupsTool", label="List Groups",
         desc="Lists the user's account groups, each with its groupId and name. Paginated; search by group name.",
         params=[SEARCH("group name"), PAGE, LIMIT(10)],
         body='''    action = "GroupList"

    def arguments(self, p: dict[str, Any]) -> dict[str, Any]:
        return compact({"q": p.get("q"), "page": to_int(p.get("page"), "page"), "limit": to_int(p.get("limit"), "limit")})
'''),
    dict(name="create_post", cls="CreatePostTool", label="Create Post",
         desc="Creates a post in SocialPilot on one or more accounts: add to queue, share now, share next, or schedule. "
              "Types: text, image, article, document (LinkedIn PDF). Instagram and Pinterest need an image.",
         params=[
             param("post_type", "Post type", kind="select", required=True, default="text",
                   llm="text, image, article or document (document = LinkedIn PDF only).",
                   options=POST_TYPE_OPTS([("text", "Text"), ("image", "Image"), ("article", "Article / link"), ("document", "Document (LinkedIn PDF)")])),
             LOGIN_IDS, *COMMON_POST_FIELDS,
             param("document_url", "Document URL", llm="For document posts: public URL of the PDF (LinkedIn only)."),
             param("document_title", "Document title", llm="For document posts: title, max 58 characters."),
             param("share_type", "When to publish", kind="select", required=False, default="queue",
                   llm="queue (add to queue), now (share now), next (share next) or schedule (use schedule_time).",
                   options=POST_TYPE_OPTS([("queue", "Add to queue"), ("now", "Share now"), ("next", "Share next"), ("schedule", "Schedule")])),
             param("schedule_time", "Schedule time",
                   human="For 'Schedule': date and time as YYYY-MM-DD HH:mm, e.g. 2026-12-24 10:00. Several times: separate with commas.",
                   llm="Required when share_type is schedule: 'YYYY-MM-DD HH:mm', e.g. '2026-12-24 10:00'. Several times comma-separated."),
             FIRST_COMMENT,
         ],
         body='''    action = "CreatePost"
    SHARE = {"queue": 0, "now": 1, "next": 2, "schedule": 3}
''' + POST_BODY_PY + '''
    def arguments(self, p: dict[str, Any]) -> dict[str, Any]:
        args = self.build_post(p, ("text", "image", "article", "document"))
        share = str(p.get("share_type") or "queue").lower()
        if share not in self.SHARE:
            raise SocialPilotError("'share_type' must be one of: queue, now, next, schedule.")
        if share == "schedule" and "scheduleDateTime" not in args:
            raise SocialPilotError("'schedule_time' is required when share_type is schedule.")
        if share != "schedule":
            args.pop("scheduleDateTime", None)
        args["shareType"] = self.SHARE[share]
        return args
'''),
    dict(name="create_draft", cls="CreateDraftTool", label="Create Draft",
         desc="Saves a new draft post in SocialPilot (text, image or article) for review before publishing. Nothing is published.",
         params=[
             param("post_type", "Draft type", kind="select", required=True, default="text", llm="text, image or article.",
                   options=POST_TYPE_OPTS([("text", "Text"), ("image", "Image"), ("article", "Article / link")])),
             LOGIN_IDS, *COMMON_POST_FIELDS,
             param("schedule_time", "Planned time", llm="Optional planned time 'YYYY-MM-DD HH:mm', saved with the draft."),
             FIRST_COMMENT,
         ],
         body='''    action = "CreateDraft"
''' + POST_BODY_PY + '''
    def arguments(self, p: dict[str, Any]) -> dict[str, Any]:
        return self.build_post(p, ("text", "image", "article"))
'''),
    dict(name="list_posts", cls="ListPostsTool", label="List Posts",
         desc="Lists SocialPilot posts by status: queued (scheduled), delivered (published), error (failed to publish) or unscheduled (scheduled time passed). Paginated, with filters.",
         params=[
             param("status", "Status", kind="select", required=True, default="queued",
                   llm="queued, delivered, error or unscheduled.",
                   options=POST_TYPE_OPTS([("queued", "Queued / scheduled"), ("delivered", "Delivered / published"),
                                           ("error", "Failed"), ("unscheduled", "Unscheduled (time passed)")])),
             SEARCH("post text"),
             param("account", "Account login IDs", llm="Optional comma-separated loginIds."),
             param("platform", "Platform", llm=PLATFORM_HELP),
             date_param("start_date", "Start date", what="Optional start date"),
             date_param("end_date", "End date", what="Optional end date"),
             param("group_id", "Group ID", llm="Queued posts only: optional group UUID."),
             param("post_type", "Post type", kind="select", required=False,
                   llm="Queued posts only: I (image), T (text), V (video) or L (link).",
                   options=POST_TYPE_OPTS([("I", "Image"), ("T", "Text"), ("V", "Video"), ("L", "Link")])),
             PAGE, LIMIT("100 for queued, 10 otherwise"),
         ],
         body='''    STATUS = {"queued": "QueuedPosts", "delivered": "DeliveredPosts", "error": "ErrorPosts", "unscheduled": "UnscheduledPosts"}

    def action_name(self, p: dict[str, Any]) -> str:
        status = str(p.get("status") or "queued").lower()
        if status not in self.STATUS:
            raise SocialPilotError("'status' must be one of: " + ", ".join(self.STATUS))
        return self.STATUS[status]

    def arguments(self, p: dict[str, Any]) -> dict[str, Any]:
        args = {
            "q": p.get("q"), "account": id_string(p.get("account"), "account"),
            "platform": platform_ids(p.get("platform")),
            "startDate": check_date(p.get("start_date"), "start_date"),
            "endDate": check_date(p.get("end_date"), "end_date"),
            "page": to_int(p.get("page"), "page"), "limit": to_int(p.get("limit"), "limit"),
        }
        if self.action_name(p) == "QueuedPosts":
            args.update({"group": p.get("group_id"), "postType": p.get("post_type")})
        return compact(args)
'''),
    dict(name="list_drafts", cls="ListDraftsTool", label="List Drafts",
         desc="Lists draft posts in the SocialPilot workspace. Paginated; filter by text, account, platform and dates.",
         params=[SEARCH("draft text"), param("account", "Account login ID", kind="number", llm="Optional single account loginId."),
                 param("platform", "Platform", llm="Optional single platform name or ID. " + PLATFORM_HELP.split(": ", 1)[1]),
                 date_param("start_date", "Start date", what="Optional start date"), date_param("end_date", "End date", what="Optional end date"),
                 PAGE, LIMIT(10)],
         body='''    action = "DraftList"

    def arguments(self, p: dict[str, Any]) -> dict[str, Any]:
        platform = platform_ids(p.get("platform"))
        if platform and "," in platform:
            raise SocialPilotError("List Drafts takes one platform at a time.")
        return compact({
            "q": p.get("q"), "account": to_int(p.get("account"), "account"),
            "platform": int(platform) if platform else None,
            "startDate": check_date(p.get("start_date"), "start_date"), "endDate": check_date(p.get("end_date"), "end_date"),
            "page": to_int(p.get("page"), "page"), "limit": to_int(p.get("limit"), "limit"),
        })
'''),
    dict(name="get_post", cls="GetPostTool", label="Get Post or Draft",
         desc="Gets the full details of one SocialPilot post (by post ID) or draft (by draft ID).",
         params=[param("post_id", "Post or draft ID", required=True, llm="The post ID (UUID) or draft ID."),
                 param("kind", "Type", kind="select", required=False, default="post", llm="post or draft.",
                       options=POST_TYPE_OPTS([("post", "Post"), ("draft", "Draft")]))],
         body='''    def action_name(self, p: dict[str, Any]) -> str:
        return "ViewDraft" if (p.get("kind") or "post") == "draft" else "ViewPost"

    def arguments(self, p: dict[str, Any]) -> dict[str, Any]:
        value = str(p.get("post_id") or "").strip()
        if not value:
            raise SocialPilotError("'post_id' is required.")
        if self.action_name(p) == "ViewDraft":
            return {"draftId": value}
        if not UUID_RE.match(value):
            raise SocialPilotError("A post ID is a UUID, e.g. 3f2b...-....; get it from List Posts.")
        return {"postId": value}
'''),
    dict(name="empty_schedule_days", cls="EmptyScheduleDaysTool", label="Empty Schedule Days",
         desc="Returns the dates within a date range on which no posts are scheduled, optionally for specific accounts. Useful for filling content gaps.",
         params=[date_param("start_date", "Start date", True, "Start date"),
                 date_param("end_date", "End date", True, "End date (today or later)"),
                 param("account", "Account login IDs", llm="Optional comma-separated loginIds.")],
         body='''    action = "EmptyScheduleDays"

    def arguments(self, p: dict[str, Any]) -> dict[str, Any]:
        start = check_date(p.get("start_date"), "start_date")
        end = check_date(p.get("end_date"), "end_date")
        if not start or not end:
            raise SocialPilotError("'start_date' and 'end_date' are required.")
        if start > end:
            raise SocialPilotError("'start_date' must be on or before 'end_date'.")
        return compact({"startDate": start, "endDate": end, "account": id_string(p.get("account"), "account")})
'''),
    dict(name="holiday_list", cls="HolidayListTool", label="Holiday Calendar",
         desc="Returns holidays from SocialPilot's holiday calendar for a date range, with name, date and description. Good for planning themed posts.",
         params=[date_param("start_date", "Start date", True, "Start date"), date_param("end_date", "End date", True, "End date"),
                 param("countries", "Countries", llm="Optional comma-separated codes: US, UK, DE, CA, NL, AU, IN, OT. Empty uses the user's saved settings.")],
         body='''    action = "HolidayList"
    COUNTRIES = {"US", "UK", "DE", "CA", "NL", "AU", "IN", "OT"}

    def arguments(self, p: dict[str, Any]) -> dict[str, Any]:
        start = check_date(p.get("start_date"), "start_date")
        end = check_date(p.get("end_date"), "end_date")
        if not start or not end:
            raise SocialPilotError("'start_date' and 'end_date' are required.")
        codes = [c.upper() for c in split_list(p.get("countries"))]
        bad = [c for c in codes if c not in self.COUNTRIES]
        if bad:
            raise SocialPilotError(f"Unknown country code(s): {', '.join(bad)}. Use: {', '.join(sorted(self.COUNTRIES))}.")
        return compact({"startDate": start, "endDate": end, "countries": ",".join(codes)})
'''),
    dict(name="page_analytics", cls="PageAnalyticsTool", label="Page Analytics",
         desc="Account-level analytics for one account (Facebook, Instagram, LinkedIn, X, YouTube, TikTok, Google Business Profile): overview totals, "
              "the per-post list (report_type post), or detail cards for chosen topics. Data is available up to yesterday.",
         params=[param("login_id", "Account login ID", kind="number", required=True, llm="loginId of the account."),
                 date_param("start_date", "Start date", what="Start date (default: 30 days ago)"),
                 date_param("end_date", "End date", what="End date (default and latest: yesterday)"),
                 param("report_type", "Report", kind="select", required=False, default="profile",
                       llm="profile for overview totals, post for the per-post list with each post's numbers.",
                       options=POST_TYPE_OPTS([("profile", "Overview totals"), ("post", "Per-post list")])),
                 param("topics", "Topics", llm="Optional, up to 4, comma-separated, returns detail cards instead of totals: "
                       "followers, reach, views, engagement, audience, clicks, reviews, publishing, performance, hashtags, overview."),
                 param("content", "Content", llm="Optional with topics, up to 2: profile, posts, reels, stories.")],
         body='''    action = "PageAnalytics"
    TOPICS = {"followers", "reach", "views", "engagement", "audience", "clicks", "reviews", "publishing", "performance", "hashtags", "overview"}
    CONTENT = {"profile", "posts", "reels", "stories"}

    def arguments(self, p: dict[str, Any]) -> dict[str, Any]:
        login_id = to_int(p.get("login_id"), "login_id")
        if login_id is None:
            raise SocialPilotError("'login_id' is required.")
        topics = [t.lower() for t in split_list(p.get("topics"))]
        content = [c.lower() for c in split_list(p.get("content"))]
        if [t for t in topics if t not in self.TOPICS] or len(topics) > 4:
            raise SocialPilotError("'topics': up to 4 of " + ", ".join(sorted(self.TOPICS)) + ".")
        if [c for c in content if c not in self.CONTENT] or len(content) > 2:
            raise SocialPilotError("'content': up to 2 of " + ", ".join(sorted(self.CONTENT)) + ".")
        report = str(p.get("report_type") or "profile").lower()
        if report not in ("profile", "post"):
            raise SocialPilotError("'report_type' must be profile or post.")
        return compact({
            "loginId": login_id, "startDate": check_date(p.get("start_date"), "start_date"),
            "endDate": check_date(p.get("end_date"), "end_date"), "reportType": report,
            "topics": topics, "content": content,
        })
'''),
    dict(name="post_performance", cls="PostPerformanceTool", label="Post Performance",
         desc="Performance metrics (likes, comments, shares, views, reach, impressions) for ONE published post, by its post ID from List Posts (delivered).",
         params=[param("post_id", "Post ID", required=True, llm="UUID of a delivered post, from list_posts with status delivered.")],
         body='''    action = "ViewPostPerformance"

    def arguments(self, p: dict[str, Any]) -> dict[str, Any]:
        value = str(p.get("post_id") or "").strip()
        if not value:
            raise SocialPilotError("'post_id' is required.")
        return {"postId": value}
'''),
    dict(name="brand_context", cls="BrandContextTool", label="Brand Voice",
         desc="Returns brand voice context (tone, style, vocabulary) learned from the user's past posts, for one account or all accounts. Use it before writing posts.",
         params=[param("login_id", "Account login ID", required=False, default="all", llm="loginId of one account, or 'all' (default).")],
         body='''    action = "getBrandContext"

    def arguments(self, p: dict[str, Any]) -> dict[str, Any]:
        value = str(p.get("login_id") or "all").strip().lower()
        if value == "all":
            return {"loginId": "all"}
        if not value.isdigit():
            raise SocialPilotError("'login_id' must be a numeric loginId or 'all'.")
        return {"loginId": int(value)}
'''),
    dict(name="list_actions", cls="ListActionsTool", label="List Actions (advanced)",
         desc="Lists every action the SocialPilot server offers, with its input schema. Use with Run Action for actions this plugin has no dedicated tool for.",
         params=[],
         body='''    def _invoke(self, tool_parameters: dict[str, Any]) -> Generator[ToolInvokeMessage, None, None]:
        try:
            tools = self.client().list_tools()
        except SocialPilotError as exc:
            raise ValueError(str(exc)) from None
        actions = [{"name": t.get("name"), "description": t.get("description", ""),
                    "input_schema": t.get("inputSchema", {})} for t in tools]
        yield self.create_json_message({"actions": actions, "count": len(actions)})
        lines = [f"- {a['name']}: {(a['description'] or '').strip().splitlines()[0] if a['description'] else ''}" for a in actions]
        yield self.create_text_message("\\n".join(lines) or "No actions available.")
'''),
    dict(name="run_action", cls="RunActionTool", label="Run Action (advanced)",
         desc="Runs any SocialPilot action by name with raw JSON arguments. Use List Actions first to see names and schemas.",
         params=[param("action", "Action name", required=True, llm="Exact SocialPilot action name from list_actions, e.g. QueuedPosts."),
                 param("arguments", "Arguments (JSON)", required=False, llm="JSON object of arguments matching the action's input schema.")],
         body='''    def _invoke(self, tool_parameters: dict[str, Any]) -> Generator[ToolInvokeMessage, None, None]:
        try:
            name = str(tool_parameters.get("action") or "").strip()
            if not name:
                raise SocialPilotError("'action' is required. Use List Actions to see the names.")
            arguments = parse_json_object(tool_parameters.get("arguments"), "arguments")
            yield from self.emit(self.client().call_tool(name, arguments))
        except SocialPilotError as exc:
            raise ValueError(str(exc)) from None
'''),
]

PY_HEADER = '''\
import re  # noqa: F401
from collections.abc import Generator  # noqa: F401
from typing import Any

from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage  # noqa: F401

from tools.base import SocialPilotMixin
from tools.sp_client import (  # noqa: F401
    SocialPilotError,
    check_date,
    compact,
    id_list,
    id_string,
    parse_json_object,
    platform_ids,
    split_list,
    to_int,
)

SCHEDULE_RE = re.compile(r"^\\d{4}-\\d{2}-\\d{2} \\d{2}:\\d{2}$")
UUID_RE = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")


'''


def dump(path: Path, data):
    path.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True, width=120), encoding="utf-8")


def generate():
    keep = {"base.py", "sp_client.py"}
    for old in (ROOT / "tools").iterdir():
        if old.is_file() and old.name not in keep:
            old.unlink()
    for t in TOOLS:
        dump(ROOT / "tools" / f"{t['name']}.yaml", {
            "identity": {"name": t["name"], "author": AUTHOR, "label": i18n(t["label"])},
            "description": {"human": i18n(t["desc"]), "llm": t["desc"]},
            "parameters": t["params"],
            "extra": {"python": {"source": f"tools/{t['name']}.py"}},
        })
        (ROOT / "tools" / f"{t['name']}.py").write_text(
            PY_HEADER + f"class {t['cls']}(SocialPilotMixin, Tool):\n" + t["body"], encoding="utf-8")

    dump(ROOT / "provider" / f"{NAME}.yaml", {
        "identity": {
            "author": AUTHOR, "name": NAME, "label": i18n("SocialPilot"),
            "description": i18n("Create, schedule and track social media posts in SocialPilot."),
            "icon": "icon.svg", "tags": ["social", "productivity"],
        },
        "credentials_for_provider": {
            "socialpilot_api_key": {
                "type": "secret-input", "required": True,
                "label": i18n("SocialPilot API key"),
                "placeholder": i18n("Paste your SocialPilot API key"),
                "help": i18n("Quickest for your own account: SocialPilot > profile icon > Security > API Key. "
                             "Use OAuth instead when other people connect their own SocialPilot accounts."),
                "url": "https://help.socialpilot.co/article/885-socialpilot-mcp-server-and-supported-integrations",
            }
        },
        "oauth_schema": {
            "client_schema": [
                {"name": "client_id", "type": "secret-input", "required": True,
                 "label": i18n("Client ID"), "placeholder": i18n("SocialPilot OAuth client ID"),
                 "help": i18n("Register an OAuth client with SocialPilot using the Redirect URI shown here (see README)."),
                 "url": "https://mcp.socialpilot.co/.well-known/oauth-authorization-server"},
                {"name": "client_secret", "type": "secret-input", "required": True,
                 "label": i18n("Client secret"), "placeholder": i18n("SocialPilot OAuth client secret")},
                {"name": "scope", "type": "text-input", "required": False, "default": "openid email",
                 "label": i18n("Scopes"), "help": i18n("Space-separated. Leave as is unless your client needs other scopes.")},
            ],
            "credentials_schema": [
                {"name": "access_token", "type": "secret-input", "label": i18n("Access token")},
                {"name": "refresh_token", "type": "secret-input", "label": i18n("Refresh token")},
            ],
        },
        "tools": [f"tools/{t['name']}.yaml" for t in TOOLS],
        "extra": {"python": {"source": f"provider/{NAME}.py"}},
    })

    dump(ROOT / "manifest.yaml", {
        "version": VERSION, "type": "plugin", "author": AUTHOR, "name": NAME,
        "label": i18n("SocialPilot"),
        "description": i18n("Create, schedule, draft and monitor social media posts across your SocialPilot accounts "
                            "(Facebook, Instagram, LinkedIn, X, TikTok, Pinterest, YouTube and more) from Dify apps and agents."),
        "icon": "icon.svg",
        "tags": ["social", "productivity"],
        "resource": {"memory": 268435456, "permission": {"tool": {"enabled": True}}},
        "plugins": {"tools": [f"provider/{NAME}.yaml"]},
        "meta": {
            "version": "0.0.1", "arch": ["amd64", "arm64"],
            "runner": {"language": "python", "version": "3.12", "entrypoint": "main"},
            "minimum_dify_version": "1.7.0",
        },
        "created_at": dt.datetime(2026, 12, 21, tzinfo=dt.timezone.utc).isoformat(),
        "privacy": "PRIVACY.md",
        "repo": REPO,
        "contact": CONTACT,
        "network": {"domains": ["mcp.socialpilot.co", "secure.socialpilot.co"]},
        "verified": False,
    })


def ignored(rel: str, patterns) -> bool:
    for pat in patterns:
        if pat.endswith("/"):
            if rel.startswith(pat) or f"/{pat}" in f"/{rel}":
                return True
        elif fnmatch.fnmatch(rel, pat) or fnmatch.fnmatch(os.path.basename(rel), pat):
            return True
    return False


def package() -> Path:
    patterns = [l.strip() for l in (ROOT / ".difyignore").read_text().splitlines() if l.strip() and not l.startswith("#")]
    out = ROOT.parent / f"{AUTHOR}-{NAME}-{VERSION}.difypkg"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        for path in sorted(ROOT.rglob("*")):
            rel = path.relative_to(ROOT).as_posix()
            if path.is_file() and not ignored(rel, patterns):
                zf.write(path, rel)
    return out


if __name__ == "__main__":
    generate()
    pkg = package()
    print(f"wrote {pkg} ({pkg.stat().st_size} bytes)")
