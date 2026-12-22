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


class GetPostTool(SocialPilotMixin, Tool):
    def action_name(self, p: dict[str, Any]) -> str:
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
