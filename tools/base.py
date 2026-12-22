from collections.abc import Generator
from typing import Any

from dify_plugin.entities.tool import ToolInvokeMessage

from tools.sp_client import SocialPilotClient, SocialPilotError, result_data, result_text


class SocialPilotMixin:
    """Shared behaviour for every SocialPilot tool. Not a Tool subclass on purpose: Dify loads
    exactly one Tool subclass per file, so each tool file combines this mixin with Tool."""

    action: str = ""

    def client(self) -> SocialPilotClient:
        return SocialPilotClient.from_credentials(self.runtime.credentials)

    def action_name(self, tool_parameters: dict[str, Any]) -> str:
        return self.action

    def arguments(self, tool_parameters: dict[str, Any]) -> dict[str, Any]:
        """Build the exact arguments the SocialPilot action expects."""
        return {}

    def emit(self, result: dict[str, Any]) -> Generator[ToolInvokeMessage, None, None]:
        data = result_data(result)
        text = result_text(result)
        if isinstance(data, dict):
            yield self.create_json_message(data)
        elif isinstance(data, list):
            yield self.create_json_message({"items": data, "count": len(data)})
        yield self.create_text_message(text or "Done.")

    def _invoke(self, tool_parameters: dict[str, Any]) -> Generator[ToolInvokeMessage, None, None]:
        try:
            action = self.action_name(tool_parameters)
            arguments = self.arguments(tool_parameters)
            yield from self.emit(self.client().call_tool(action, arguments))
        except SocialPilotError as exc:
            raise ValueError(str(exc)) from None
