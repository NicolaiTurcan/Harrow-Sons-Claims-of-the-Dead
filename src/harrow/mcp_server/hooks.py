"""The console's hooks, as FastMCP middleware around every tool call.

`AuditHook` runs outside `SecretGuard`, so it records the guard's refusals too.
"""

from collections.abc import Mapping

import mcp_types as mt
from fastmcp.exceptions import ToolError
from fastmcp.server.middleware import CallNext, Middleware, MiddlewareContext
from fastmcp.tools import ToolResult

from harrow.engine.cases.schema import CANONICAL_LANGUAGE
from harrow.mcp_server.console import GRANTS, Console
from harrow.telemetry.store import Event, Session, TelemetryStore

CONSOLE_THREAD = "gm"
"""The thread of the console's telemetry session, and of a call that names no playthrough."""


class SecretGuard(Middleware):
    """Checks a call before its tool runs, and the answer of a tool that reads; a refusal
    changes nothing and comes back as a tool error with its reason."""

    def __init__(self, console: Console) -> None:
        self.console = console

    async def on_call_tool(
        self,
        context: MiddlewareContext[mt.CallToolRequestParams],
        call_next: CallNext[mt.CallToolRequestParams, ToolResult],
    ) -> ToolResult:
        tool, arguments = context.message.name, context.message.arguments or {}
        if tool in GRANTS:
            async with self.console.writing:
                await self.console.check(tool, arguments)
                return await call_next(context)
        await self.console.check(tool, arguments)
        result = await call_next(context)
        await self.console.check_answer(arguments, result.structured_content)
        return result


class AuditHook(Middleware):
    """Records every call, allowed or refused, as a `gm_tool` event in the telemetry."""

    def __init__(self, console: Console, store: TelemetryStore) -> None:
        self.console = console
        self.store = store
        self.session_id: int | None = None

    async def on_call_tool(
        self,
        context: MiddlewareContext[mt.CallToolRequestParams],
        call_next: CallNext[mt.CallToolRequestParams, ToolResult],
    ) -> ToolResult:
        tool, arguments = context.message.name, context.message.arguments or {}
        reason: str | None = "the tool failed"
        try:
            result = await call_next(context)
            reason = None
            return result
        except ToolError as error:
            reason = str(error)
            raise
        finally:
            await self.record(tool, arguments, reason)

    async def record(self, tool: str, arguments: Mapping[str, object], reason: str | None) -> None:
        thread_id = arguments.get("thread_id")
        thread = thread_id if isinstance(thread_id, str) else CONSOLE_THREAD
        event = Event.model_validate(
            {
                "kind": "gm_tool",
                "data": {
                    "tool": tool,
                    "arguments": dict(arguments),
                    "allowed": reason is None,
                    "reason": reason,
                },
            }
        )
        session_id = self.session()
        if session_id is not None:
            self.store.add_events(session_id, thread, await self.console.turn(thread), [event])

    def session(self) -> int | None:
        """The console's own telemetry session, started with its first call."""
        if self.session_id is None:
            self.session_id = self.store.start_session(
                Session(
                    thread_id=CONSOLE_THREAD,
                    case_id=CONSOLE_THREAD,
                    language=CANONICAL_LANGUAGE,
                    profile=CONSOLE_THREAD,
                )
            )
        return self.session_id
