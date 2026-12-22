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


class HolidayListTool(SocialPilotMixin, Tool):
    action = "HolidayList"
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
