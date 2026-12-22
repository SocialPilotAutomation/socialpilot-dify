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


class ListAccountsTool(SocialPilotMixin, Tool):
    action = "AccountList"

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
