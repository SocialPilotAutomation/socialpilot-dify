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


class BrandContextTool(SocialPilotMixin, Tool):
    action = "getBrandContext"

    def arguments(self, p: dict[str, Any]) -> dict[str, Any]:
        value = str(p.get("login_id") or "all").strip().lower()
        if value == "all":
            return {"loginId": "all"}
        if not value.isdigit():
            raise SocialPilotError("'login_id' must be a numeric loginId or 'all'.")
        return {"loginId": int(value)}
