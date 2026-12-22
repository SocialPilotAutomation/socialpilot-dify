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


class ListPostsTool(SocialPilotMixin, Tool):
    STATUS = {"queued": "QueuedPosts", "delivered": "DeliveredPosts", "error": "ErrorPosts", "unscheduled": "UnscheduledPosts"}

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
