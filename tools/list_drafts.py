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


class ListDraftsTool(SocialPilotMixin, Tool):
    action = "DraftList"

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
