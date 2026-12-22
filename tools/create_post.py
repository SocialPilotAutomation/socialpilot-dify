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

SCHEDULE_RE = re.compile(r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}$")
UUID_RE = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")


class CreatePostTool(SocialPilotMixin, Tool):
    action = "CreatePost"
    SHARE = {"queue": 0, "now": 1, "next": 2, "schedule": 3}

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
