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


class PageAnalyticsTool(SocialPilotMixin, Tool):
    action = "PageAnalytics"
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
