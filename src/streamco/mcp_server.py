"""The support tools over MCP.

Two uses: `streamco mcp` serves them to any MCP client over stdio, and the web app's agent reaches its
tools through `McpTools`, which speaks the same protocol in-process. The account is fixed on the
server side, so no client can ask for a different one.
"""

from __future__ import annotations

import asyncio
import functools
import json
import os
import threading
from typing import Any

from mcp import Client
from mcp.server import MCPServer

from .db import load_rows, make_engine
from .tools import SupportTools, ToolError, ToolTimeout


def build_server(tools: SupportTools) -> MCPServer:
    server = MCPServer("streamco-support", instructions="Support tools for one StreamCo member.", log_level="WARNING")
    for name in [*tools.READS, *tools.WRITES]:
        server.add_tool(_wrap(tools, name), name=name, description=getattr(SupportTools, name).__doc__, structured_output=False)
    return server


def _wrap(tools: SupportTools, name: str):
    fn = getattr(tools, name)

    @functools.wraps(fn)
    def call(**kwargs: Any) -> str:
        try:
            return json.dumps({"ok": tools.call(name, kwargs)}, ensure_ascii=False)
        except ToolError as e:
            return json.dumps({"error": e.code, "message": str(e)})
        except ToolTimeout as e:
            return json.dumps({"timeout": str(e)})

    call.__annotations__ = {**{k: "str" for k in fn.__annotations__ if k != "return"}, "return": "str"}
    return call


class McpTools:
    """Same `.call()` as SupportTools, but every call goes through an MCP client."""

    READS, WRITES = SupportTools.READS, SupportTools.WRITES

    def __init__(self, tools: SupportTools):
        self.account_id, self.engine = tools.account_id, tools.engine
        self._loop = asyncio.new_event_loop()
        self._ready, self._stop = threading.Event(), asyncio.Event()
        self._error: BaseException | None = None
        self._thread = threading.Thread(target=self._run, args=(build_server(tools),), daemon=True)
        self._thread.start()
        self._ready.wait(10)
        if self._error:
            raise self._error

    def _run(self, server: MCPServer) -> None:
        async def hold():
            try:
                async with Client(server) as self._client:
                    self._ready.set()
                    await self._stop.wait()
            except BaseException as e:
                self._error = e
                self._ready.set()

        self._loop.run_until_complete(hold())

    def call(self, name: str, args: dict | None = None) -> dict:
        result = asyncio.run_coroutine_threadsafe(self._client.call_tool(name, args or {}), self._loop).result(30)
        text = "".join(getattr(c, "text", "") for c in result.content)
        try:
            out = json.loads(text)
        except json.JSONDecodeError as e:  # the MCP layer refused the call, for example bad arguments
            raise ToolError("bad_arguments", text) from e
        if "timeout" in out:
            raise ToolTimeout(out["timeout"])
        if "error" in out:
            raise ToolError(out["error"], out["message"])
        return out["ok"]

    def close(self) -> None:
        self._loop.call_soon_threadsafe(self._stop.set)
        self._thread.join(5)


def main() -> None:
    from .worlds import WORLDS

    engine = make_engine()
    load_rows(engine, WORLDS[os.getenv("STREAMCO_SITUATION", "true_duplicate")].rows)
    build_server(SupportTools(engine, "acc_1")).run("stdio")
