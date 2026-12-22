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


class ListActionsTool(SocialPilotMixin, Tool):
    def _invoke(self, tool_parameters: dict[str, Any]) -> Generator[ToolInvokeMessage, None, None]:
        try:
            tools = self.client().list_tools()
        except SocialPilotError as exc:
            raise ValueError(str(exc)) from None
        actions = [{"name": t.get("name"), "description": t.get("description", ""),
                    "input_schema": t.get("inputSchema", {})} for t in tools]
        yield self.create_json_message({"actions": actions, "count": len(actions)})
        lines = [f"- {a['name']}: {(a['description'] or '').strip().splitlines()[0] if a['description'] else ''}" for a in actions]
        yield self.create_text_message("\n".join(lines) or "No actions available.")
