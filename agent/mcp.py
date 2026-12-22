"""MCP (Model Context Protocol) — 에이전트가 MCP 서버의 도구를 빌려 쓰는 쪽 (MCP 의 바깥쪽 = 클라이언트 · 호스트).

    MCP 서버 (안쪽: 사내 시스템을 도구로)  ── 도구 목록 · 호출 ──  이 에이전트 (바깥쪽)  ── 모델 (로컬 · API · CLI)

등록: config/connections.yaml 의 mcp_servers (관리 화면 '상태 · 연결' › MCP 서버) — config.McpServer.
실행에 붙는 길 두 가지:
  - 용도(역할)의 tools 에 'mcp__<서버>' (그 서버 도구 전부) 또는 'mcp__<서버>__<도구>' (하나) — Claude Code 역할 파일과 같은 이름
  - 하네스 AGENT.md 머리말의 'mcp: [<서버>, …]' — 그 하네스를 고른 실행 전부 (harness.mcp_names)
도구 이름은 mcp__<서버>__<도구>. 권한은 서버가 readOnlyHint 를 준 도구(와 read_tools)만 '읽기'(바로 실행),
나머지는 'send' — 사내 API 의 api_send 처럼 실행 전에 사람이 승인한다.

연결: 서버마다 프로세스(stdio) 또는 HTTP 세션 하나를 백그라운드 이벤트 루프(스레드 하나)에 붙여 두고 여러 실행이 같이 쓴다.
연결 열쇠 = 서버 이름 + 넘긴 값의 해시 — 설정·계정이 바뀌면(로그인 모드에서 사람마다 계정이 다르면) 따로 띄운다.
오래 안 쓴 연결은 닫고, 죽은 서버는 다음 호출에서 다시 띄운다.
비밀 값(${secret:…} · 이어 둔 사내 API 의 계정)은 서버 프로세스의 환경변수 · HTTP 헤더로만 넘기고, 도구 결과에 섞여 오면 가린다.
결과에 든 이미지는 실행 폴더에 저장해 대화 화면에 붙이고(image_store — 사내 API 이미지와 같은 길), 모델에게는 한 줄 설명만 준다.
"""
from __future__ import annotations

import asyncio
import atexit
import base64
import binascii
import concurrent.futures
import hashlib
import json
import logging
import os
import re
import sys
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Iterable

from pydantic import BaseModel

from agent import config, image_store, imaging
from agent.config import McpServer, Settings
from agent.tools.base import Failed, Tool, ToolContext, ToolError, _strip_titles

log = logging.getLogger(__name__)

PREFIX = "mcp__"
SERVER_NAME = re.compile(r"^[a-z0-9](?:[a-z0-9-]|_(?!_)){0,31}$")   # 도구 이름을 '__' 로 나누므로 밑줄 두 개는 안 된다
SECRET_REF = re.compile(r"\$\{secret:([A-Za-z_][A-Za-z0-9_]{0,63})\}")
CONNECT_TIMEOUT = 40        # 서버를 띄워 도구 목록까지 받는 최대 시간(초)
IDLE_SECONDS = 15 * 60      # 이만큼 안 쓴 연결은 닫는다 (다음 호출에서 다시 띄운다)
MAX_TOOLS = 20              # 한 실행에 붙이는 MCP 도구 수 (소형 모델은 도구가 많으면 엉뚱한 것을 고른다)
INSTRUCTIONS_CHARS = 600    # 시스템 지침에 넣는 서버 안내 길이
_PYTHON = {"python", "python.exe", "python3", "py"}


class ConnectError(Exception):
    """MCP 서버를 띄우거나 붙지 못했다 (모델·화면에 보일 한국어 이유)."""


# ───────────────────────── 이름

def is_ref(name: str) -> bool:
    """용도 tools 의 MCP 항목인지: mcp__<서버> 또는 mcp__<서버>__<도구>."""
    return name.startswith(PREFIX) and len(name) > len(PREFIX)


def split_ref(ref: str) -> tuple[str, str]:
    server, _, tool = ref[len(PREFIX):].partition("__")
    return server, tool


def tool_name(server: str, remote: str) -> str:
    """모델에게 보일 도구 이름. 함수 이름 규칙(영문·숫자·_·-, 64자)에 맞춘다."""
    safe = re.sub(r"[^A-Za-z0-9_-]", "_", remote) or "tool"
    name = f"{PREFIX}{server}__{safe}"
    if len(name) > 64:
        name = name[:55] + "_" + hashlib.sha1(remote.encode()).hexdigest()[:8]
    return name


def refs(profile_tools: Iterable[str], harness_servers: Iterable[str] = ()) -> list[str]:
    """이 실행에 붙일 MCP 항목: 용도의 mcp__… + 하네스가 붙인 서버 (겹치면 한 번)."""
    out = [t for t in profile_tools if is_ref(t)]
    for name in harness_servers:
        if f"{PREFIX}{name}" not in out:
            out.append(f"{PREFIX}{name}")
    return out


# ───────────────────────── 띄우는 값 (비밀 포함 — 화면 · 기록에 내지 않는다)

@dataclass
class Launch:
    server: McpServer
    command: str = ""
    args: list[str] = field(default_factory=list)
    cwd: str = ""
    env: dict[str, str] = field(default_factory=dict)
    url: str = ""
    headers: dict[str, str] = field(default_factory=dict)
    secrets: set[str] = field(default_factory=set)   # 결과에서 가릴 값
    log_file: Path | None = None
    key: str = ""


def _resolve(server: McpServer, value: str, secrets: set[str]) -> str:
    def repl(m: re.Match) -> str:
        found = config.get_secret(m.group(1))
        if not found:
            raise ConnectError(f"MCP 서버 '{server.name}' 에 넘길 값 '{m.group(1)}' 이 저장돼 있지 않습니다 — 관리자가 "
                               "config/secrets.yaml(또는 환경변수)에 넣어야 합니다")
        secrets.add(found)
        return found
    return SECRET_REF.sub(repl, value)


def _api_env(settings: Settings, server: McpServer, secrets: set[str]) -> dict[str, str]:
    """이어 둔 사내 API 의 주소·계정 → API_* 환경변수. 계정은 api_get 과 같은 규칙(로그인 모드면 그 사람 계정)으로 찾는다."""
    from agent import apiauth
    api = next((a for a in settings.apis if a.name == server.api), None)
    if api is None:
        raise ConnectError(f"MCP 서버 '{server.name}' 에 이어 둔 사내 API '{server.api}' 가 등록돼 있지 않습니다")
    env = {"API_NAME": api.name, "API_BASE_URL": api.base_url}
    if not api.verify_tls:
        env["API_VERIFY_TLS"] = "0"
    a = api.auth
    if a is None:
        return env
    if apiauth.missing(api):
        raise ConnectError(f"MCP 서버 '{server.name}' 가 쓰는 사내 API '{api.name}' 의 계정이 없습니다. "
                           + apiauth.missing_message(api))
    if a.kind == "login":
        user, password = apiauth.secret(api, a.username_secret) or "", apiauth.secret(api, a.password_secret) or ""
        env.update(API_LOGIN_URL=a.login_url, API_USERNAME=user, API_PASSWORD=password)
        secrets.add(password)   # 아이디는 가리지 않는다 — 통계 · 활동 결과에 사람 이름으로 나온다 (비밀번호 · 토큰만 가린다)
    else:
        token = apiauth.secret(api, a.secret) or ""
        env.update(API_TOKEN=token, API_AUTH_HEADER=a.header, API_AUTH_PREFIX=a.prefix)
        secrets.add(token)
    return env


def installed() -> bool:
    try:
        import mcp  # noqa: F401
        return True
    except ImportError:
        return False


def launch_of(settings: Settings, server: McpServer) -> Launch:
    """서버를 띄우는(붙는) 데 쓸 값. 값이 모자라면 ConnectError (사용자 · 관리자가 할 일)."""
    if not installed():
        raise ConnectError("MCP 패키지(mcp)가 이 서버에 설치돼 있지 않습니다 — 관리자가 requirements.txt 로 설치해야 합니다")
    secrets: set[str] = set()
    out = Launch(server=server)
    if server.transport == "http":
        if not server.url.startswith(("http://", "https://")):
            raise ConnectError(f"MCP 서버 '{server.name}' 의 주소가 http:// · https:// 로 시작하지 않습니다")
        out.url = server.url
        out.headers = {k: _resolve(server, v, secrets) for k, v in server.headers.items()}
    else:
        if not server.command.strip():
            raise ConnectError(f"MCP 서버 '{server.name}' 에 띄울 프로그램(command)이 없습니다")
        out.command = sys.executable if server.command.strip().lower() in _PYTHON else server.command.strip()
        out.args = [_resolve(server, a, secrets) for a in server.args]
        out.cwd = str(settings.path(server.cwd)) if server.cwd else ""
        env = _api_env(settings, server, secrets) if server.api else {}
        env.update({k: _resolve(server, v, secrets) for k, v in server.env.items()})
        env.setdefault("PYTHONIOENCODING", "utf-8")
        windir = os.environ.get("WINDIR") or os.environ.get("SYSTEMROOT")
        if windir:   # SDK 가 물려주지 않는 값 — 이것이 없으면 Pillow 같은 라이브러리가 Windows 글꼴을 못 찾는다 (한글이 네모로)
            env.setdefault("WINDIR", windir)
        out.env = env
        out.log_file = settings.data_path / "logs" / f"mcp-{server.name}.log"
    out.secrets = {s for s in secrets if len(s) >= 4}
    raw = json.dumps([server.transport, out.command, out.args, out.cwd, out.env, out.url, out.headers], sort_keys=True)
    out.key = f"{server.name}|{hashlib.sha256(raw.encode()).hexdigest()[:16]}"
    return out


# ───────────────────────── 연결 (백그라운드 이벤트 루프 안에서만 만진다)

def _leaf(e: BaseException) -> BaseException:
    while isinstance(e, BaseExceptionGroup) and e.exceptions:
        e = e.exceptions[0]
    return e


def _describe(e: BaseException) -> str:
    e = _leaf(e)
    if isinstance(e, FileNotFoundError) or (isinstance(e, OSError) and getattr(e, "winerror", None) == 2):
        return f"서버 프로그램을 찾지 못했습니다 ({e})"
    if isinstance(e, OSError):
        return f"서버 프로그램을 띄우지 못했습니다 ({type(e).__name__}: {e})"
    msg = str(e) or type(e).__name__
    return msg if isinstance(e, ConnectError) else f"{type(e).__name__}: {msg}"


def _closed(e: BaseException) -> bool:
    """서버와의 연결이 끊긴 오류인지 (서버 프로세스가 죽음 등)."""
    import anyio
    from mcp.shared.exceptions import MCPError
    e = _leaf(e)
    if isinstance(e, (anyio.ClosedResourceError, anyio.BrokenResourceError, anyio.EndOfStream, BrokenPipeError,
                      ConnectionError)):
        return True
    return isinstance(e, MCPError) and (e.error.code == -32000 or "closed" in e.error.message.lower())


def _timed_out(e: BaseException) -> bool:
    from mcp.shared.exceptions import MCPError
    e = _leaf(e)
    return isinstance(e, (asyncio.TimeoutError, TimeoutError)) or (
        isinstance(e, MCPError) and (e.error.code == -32001 or "timed out" in e.error.message.lower()))


def _tail(path: Path | None, lines: int = 6) -> str:
    if path is None or not path.is_file():
        return ""
    try:
        text = path.read_text(encoding="utf-8", errors="replace").strip().splitlines()[-lines:]
    except OSError:
        return ""
    return " / ".join(x.strip() for x in text if x.strip())[-500:]


class _Conn:
    def __init__(self, launch: Launch):
        self.launch = launch
        self.client: Any = None
        self.tools: list[Any] = []
        self.instructions = ""
        self.server_info: Any = None
        self.error = ""
        self.started = 0.0
        self.last_used = time.monotonic()
        self._stop: asyncio.Event | None = None
        self._task: asyncio.Task | None = None

    @property
    def alive(self) -> bool:
        return self.client is not None and self._task is not None and not self._task.done()

    async def start(self, timeout: float) -> None:
        self._stop = asyncio.Event()
        ready: asyncio.Future = asyncio.get_running_loop().create_future()
        self._task = asyncio.create_task(self._own(ready))
        try:
            await asyncio.wait_for(asyncio.shield(ready), timeout)
        except asyncio.TimeoutError:
            await self.stop()
            raise ConnectError(f"{timeout:.0f}초 안에 연결되지 않았습니다" + self._log_note())

    def _log_note(self) -> str:
        tail = _tail(self.launch.log_file)
        return f" — 서버 기록 끝부분: {tail}" if tail else ""

    async def _own(self, ready: asyncio.Future) -> None:
        """연결을 열고 닫는 일은 이 작업 하나가 한다 (anyio 는 연 작업에서 닫아야 한다). 호출은 다른 작업에서 해도 된다."""
        from mcp import Client
        from mcp.types import Implementation
        launch, logf = self.launch, None
        info = Implementation(name="agent", title="AI Agent", version="1.0")
        try:
            if launch.server.transport == "http":
                import httpx2
                from mcp.client.streamable_http import streamable_http_client
                from mcp.shared._httpx_utils import create_mcp_http_client
                read = max(300.0, launch.server.timeout + 30)
                async with create_mcp_http_client(headers=launch.headers or None,
                                                  timeout=httpx2.Timeout(30.0, read=read)) as http:
                    async with Client(streamable_http_client(launch.url, http_client=http), client_info=info) as c:
                        await self._ready(c, ready)
            else:
                from mcp.client.stdio import StdioServerParameters, stdio_client
                if launch.log_file is not None:
                    launch.log_file.parent.mkdir(parents=True, exist_ok=True)
                    logf = open(launch.log_file, "a", encoding="utf-8", errors="replace")   # noqa: SIM115 — 서버의 stderr
                    logf.write(f"\n--- {time.strftime('%Y-%m-%d %H:%M:%S')} 시작: {launch.command} {' '.join(launch.args)}\n")
                    logf.flush()
                params = StdioServerParameters(command=launch.command, args=launch.args, env=launch.env or None,
                                               cwd=launch.cwd or None, encoding_error_handler="replace")
                async with Client(stdio_client(params, errlog=logf or sys.stderr), client_info=info) as c:
                    await self._ready(c, ready)
        except asyncio.CancelledError:
            if not ready.done():
                ready.set_exception(ConnectError("연결을 멈췄습니다"))
            raise
        except BaseException as e:  # noqa: BLE001 — anyio 는 ExceptionGroup 으로 감싸 올린다
            self.error = _describe(e)
            if not ready.done():
                ready.set_exception(ConnectError(self.error + self._log_note()))
        finally:
            self.client = None
            if logf is not None:
                logf.close()

    async def _ready(self, c: Any, ready: asyncio.Future) -> None:
        tools, cursor = [], None
        while True:   # 도구 목록은 쪽으로 나뉘어 올 수 있다
            page = await c.list_tools(cursor=cursor)
            tools += list(page.tools)
            cursor = page.next_cursor
            if not cursor:
                break
        self.client, self.tools, self.instructions = c, tools, c.instructions or ""
        self.server_info, self.started = c.server_info, time.time()
        if not ready.done():
            ready.set_result(None)
        assert self._stop is not None
        await self._stop.wait()

    async def call(self, remote: str, args: dict[str, Any], timeout: float) -> Any:
        self.last_used = time.monotonic()
        if not self.alive:
            raise ConnectError("MCP 서버와 연결이 끊겼습니다" + self._log_note())
        try:
            return await asyncio.wait_for(self.client.call_tool(remote, args, read_timeout_seconds=timeout), timeout + 5)
        finally:
            self.last_used = time.monotonic()

    async def stop(self) -> None:
        if self._stop is not None:
            self._stop.set()
        if self._task is not None and not self._task.done():
            try:
                await asyncio.wait_for(asyncio.shield(self._task), 8)
            except BaseException:  # noqa: BLE001 — 안 닫히면 끊는다
                self._task.cancel()


class Hub:
    """MCP 연결들을 들고 있는 백그라운드 이벤트 루프 (데몬 스레드 하나). 실행 스레드들은 동기 함수로 부른다."""

    def __init__(self) -> None:
        self._loop: asyncio.AbstractEventLoop | None = None
        self._thread: threading.Thread | None = None
        self._guard = threading.Lock()
        self._conns: dict[str, _Conn] = {}
        self._locks: dict[str, asyncio.Lock] = {}

    def _ensure(self) -> asyncio.AbstractEventLoop:
        with self._guard:
            if self._loop is None or self._thread is None or not self._thread.is_alive():
                # Windows: 하위 프로세스(stdio 서버)는 Proactor 루프에서만 띄울 수 있다
                loop = asyncio.ProactorEventLoop() if sys.platform == "win32" else asyncio.new_event_loop()
                thread = threading.Thread(target=self._serve, args=(loop,), name="mcp-hub", daemon=True)
                thread.start()
                self._loop, self._thread = loop, thread
                asyncio.run_coroutine_threadsafe(self._reap(), loop)
            return self._loop

    @staticmethod
    def _serve(loop: asyncio.AbstractEventLoop) -> None:
        asyncio.set_event_loop(loop)
        loop.run_forever()

    def _wait(self, coro: Any, timeout: float, cancel: threading.Event | None = None, what: str = "") -> Any:
        fut = asyncio.run_coroutine_threadsafe(coro, self._ensure())
        deadline = time.monotonic() + timeout
        while True:
            try:
                return fut.result(timeout=0.25)
            except concurrent.futures.TimeoutError:
                if cancel is not None and cancel.is_set():
                    fut.cancel()
                    raise ToolError(f"사용자가 실행을 중지해 MCP {what or '호출'}을 멈췄습니다")
                if time.monotonic() > deadline:
                    fut.cancel()
                    raise ToolError(f"MCP {what or '호출'}이 {timeout:.0f}초 안에 끝나지 않았습니다 (시간 초과)")

    async def _get(self, launch: Launch) -> _Conn:
        lock = self._locks.setdefault(launch.key, asyncio.Lock())
        async with lock:
            conn = self._conns.get(launch.key)
            if conn is not None and conn.alive:
                return conn
            if conn is not None:
                await conn.stop()
            conn = _Conn(launch)
            await conn.start(CONNECT_TIMEOUT)
            self._conns[launch.key] = conn
            return conn

    async def _call(self, launch: Launch, remote: str, args: dict[str, Any], read: bool) -> Any:
        conn = await self._get(launch)
        try:
            return await conn.call(remote, args, launch.server.timeout)
        except asyncio.TimeoutError:
            raise
        except BaseException as e:  # noqa: BLE001
            if not _closed(e) and not isinstance(e, ConnectError):
                raise
            await conn.stop()
            if not read:   # 바꾸는 도구는 다시 보내지 않는다 (이미 됐을 수도 있다)
                raise ConnectError("MCP 서버와 연결이 끊겼습니다 — 데이터를 바꾸는 도구라 다시 보내지 않았습니다. 실제로 됐는지 "
                                   "조회해서 확인하세요" + conn._log_note()) from e
            conn = await self._get(launch)   # 죽은 서버는 다시 띄워 한 번 더
            return await conn.call(remote, args, launch.server.timeout)

    async def _reap(self) -> None:
        while True:
            await asyncio.sleep(60)
            now = time.monotonic()
            for key, conn in list(self._conns.items()):
                if now - conn.last_used > IDLE_SECONDS:
                    self._conns.pop(key, None)
                    await conn.stop()

    # ── 실행 스레드에서 부르는 것

    def connect(self, launch: Launch, cancel: threading.Event | None = None) -> _Conn:
        try:
            return self._wait(self._get(launch), CONNECT_TIMEOUT + 15, cancel, "서버 연결")
        except ConnectError:
            raise
        except ToolError as e:
            raise ConnectError(str(e)) from e

    def call(self, launch: Launch, remote: str, args: dict[str, Any], read: bool,
             cancel: threading.Event | None = None) -> Any:
        try:
            return self._wait(self._call(launch, remote, args, read), launch.server.timeout + CONNECT_TIMEOUT + 20,
                              cancel, "도구 호출")
        except ToolError:
            raise
        except ConnectError as e:
            raise ToolError(f"MCP 서버 '{launch.server.name}': {e}") from e
        except Exception as e:  # noqa: BLE001 — 시간 초과 · 서버가 돌려준 오류 등
            if _timed_out(e):
                raise ToolError(f"MCP 도구 '{remote}' 가 {launch.server.timeout:.0f}초 안에 끝나지 않았습니다 (시간 초과). 서버가 느리면 "
                                "조건(기간 등)을 좁혀 다시 하세요") from e
            raise ToolError(f"MCP 서버 '{launch.server.name}' 의 '{remote}' 호출 실패: {_describe(e)}") from e

    def status(self) -> list[dict[str, Any]]:
        """연결된 서버 (화면 표시용 — 비밀 값은 없다)."""
        return [{"name": c.launch.server.name, "alive": c.alive, "tools": len(c.tools),
                 "started": c.started, "idle": round(time.monotonic() - c.last_used)} for c in list(self._conns.values())]

    def known(self, server: McpServer) -> list[dict[str, Any]] | None:
        """이미 연결돼 있으면 그 서버의 도구 [{name, description, read}], 아니면 None (새로 띄우지 않는다)."""
        conn = next((c for c in list(self._conns.values()) if c.launch.server.name == server.name and c.alive), None)
        return _listing(conn.tools, server) if conn else None

    def close(self, name: str) -> None:
        """그 이름의 연결을 모두 닫는다 (설정을 바꾸거나 지웠을 때)."""
        if self._loop is None:
            return
        conns = [c for k, c in list(self._conns.items()) if k.split("|", 1)[0] == name]
        for c in conns:
            self._conns.pop(c.launch.key, None)

        async def stop_them() -> None:   # gather 는 루프 안에서 불러야 한다
            await asyncio.gather(*(c.stop() for c in conns), return_exceptions=True)

        if conns:
            try:
                self._wait(stop_them(), 20)
            except ToolError:
                pass

    def close_all(self) -> None:
        with self._guard:
            loop, thread = self._loop, self._thread
            self._loop = self._thread = None
        if loop is None:
            return
        conns = list(self._conns.values())
        self._conns.clear()
        self._locks.clear()

        async def stop_all() -> None:
            await asyncio.gather(*(c.stop() for c in conns), return_exceptions=True)
            for task in asyncio.all_tasks():
                if task is not asyncio.current_task():
                    task.cancel()

        try:
            asyncio.run_coroutine_threadsafe(stop_all(), loop).result(30)
        except Exception:  # noqa: BLE001
            pass
        loop.call_soon_threadsafe(loop.stop)
        if thread is not None:
            thread.join(10)


hub = Hub()
atexit.register(hub.close_all)


# ───────────────────────── 도구로 감싸기

class _NoArgs(BaseModel):
    pass


def _unused(ctx: ToolContext, **_: Any) -> str:   # McpTool 은 call 을 직접 쓴다
    raise ToolError("MCP 도구는 call 로 부른다")


@dataclass
class McpTool(Tool):
    server: str = ""
    remote: str = ""
    input_schema: dict[str, Any] = field(default_factory=dict)
    approval: str = ""      # 승인 창에 보일 이유 (safety.approval_reason)

    def schema(self) -> dict[str, Any]:
        return {"type": "function", "function": {"name": self.name, "description": self.description,
                                                 "parameters": self.input_schema}}

    def call(self, ctx: ToolContext, arguments: dict[str, Any]) -> str:
        args = _coerce(dict(arguments or {}), self.input_schema)
        _check_args(args, self.input_schema)
        server = next((s for s in ctx.settings.mcp_servers if s.name == self.server), None)
        if server is None or not server.enabled:
            raise ToolError(f"MCP 서버 '{self.server}' 가 이제 등록돼 있지 않거나 꺼져 있습니다")
        try:
            launch = launch_of(ctx.settings, server)
        except ConnectError as e:
            raise ToolError(str(e)) from e
        res = hub.call(launch, self.remote, args, read=self.permission == "read", cancel=ctx.cancel)
        return result_text(res, launch.secrets, lambda blocks: _show(ctx, server, self.remote, blocks))


def _model_schema(schema: dict[str, Any] | None) -> dict[str, Any]:
    out = json.loads(json.dumps(schema or {}))
    if not isinstance(out, dict):
        out = {}
    out.pop("$schema", None)
    _strip_titles(out)
    out["type"] = "object"
    out.setdefault("properties", {})
    return out


def _coerce(args: dict[str, Any], schema: dict[str, Any]) -> dict[str, Any]:
    """소형 모델이 숫자·참거짓을 글자로 보내는 경우("3", "true")를 스키마 형식으로 바꾼다 (맨 위 칸만)."""
    props = schema.get("properties") or {}
    for key, value in list(args.items()):
        spec = props.get(key) or {}
        types = {spec.get("type")} | {x.get("type") for x in spec.get("anyOf") or [] if isinstance(x, dict)}
        if not isinstance(value, str):
            continue
        v = value.strip()
        if "integer" in types and re.fullmatch(r"-?\d+", v):
            args[key] = int(v)
        elif "number" in types and re.fullmatch(r"-?\d+(\.\d+)?", v):
            args[key] = float(v)
        elif "boolean" in types and v.lower() in ("true", "false"):
            args[key] = v.lower() == "true"
        elif "array" in types and v.startswith("["):
            try:
                args[key] = json.loads(v)
            except ValueError:
                pass
    return args


def _check_args(args: dict[str, Any], schema: dict[str, Any]) -> None:
    import jsonschema
    try:
        jsonschema.validate(args, schema)
    except jsonschema.ValidationError as e:
        where = "/".join(map(str, e.absolute_path)) or "인자"
        raise ToolError(f"인자가 도구의 모양과 맞지 않습니다 ({where}: {e.message}) — 서버에 보내지 않았습니다. "
                        f"받는 모양: {json.dumps(schema, ensure_ascii=False)[:700]}") from e
    except jsonschema.SchemaError:
        pass   # 서버가 준 스키마가 이상하면 서버에 맡긴다


def _show(ctx: ToolContext, server: McpServer, remote: str, blocks: list[Any]) -> str:
    """도구가 준 이미지를 실행 폴더에 저장하고 대화 화면에 붙인다 → 모델에게 줄 설명. 바이트는 모델 입력 · 실행 기록에 넣지 않는다.
    이름은 블록의 _meta.title (없으면 도구 이름 + 번호)."""
    seen: dict[str, int] = ctx.memo.setdefault("mcp_images", {})   # 소형 모델은 같은 도구를 또 부른다 — 같은 그림은 한 번만 붙인다
    added: list[dict[str, Any]] = []
    again = over = 0
    for n, block in enumerate(blocks, 1):
        try:
            data = base64.b64decode(getattr(block, "data", "") or "", validate=True)
        except (binascii.Error, ValueError):
            data = b""
        key = hashlib.sha256(data).hexdigest()
        if data and key in seen:
            again += 1
            continue
        if image_store.room(ctx.memo) <= 0:
            over += 1
            continue
        fmt = imaging.sniff(data)
        title = str((getattr(block, "meta", None) or {}).get("title") or f"{remote} {n}")[:200]
        entry = image_store.record(ctx.memo, ctx.run_dir, f"MCP {server.title or server.name}", remote, ok=bool(fmt),
                                   reason="" if fmt else "이미지가 아닌 데이터", data=data, fmt=fmt, label=title)
        added.append(entry)
        if entry["ok"]:
            seen[key] = entry["id"]
    ok = [e for e in added if e["ok"]]
    out = []
    if ok:
        out.append(f"🖼 이미지 {len(ok)}장을 대화 화면에 붙였습니다 ({', '.join(e['label'] for e in ok)}).")
    if again:
        out.append(f"🖼 이미지 {again}장은 이미 대화 화면에 붙어 있어 다시 붙이지 않았습니다.")
    if over:
        out.append(f"이미지 {over}장은 한 실행에서 붙일 수 있는 수({image_store.MAX_PER_RUN}장)를 넘어 붙이지 않았습니다.")
    out += [image_store.line_for(e) for e in added if not e["ok"]]
    if ok or again:
        out.append("너는 이미지 내용을 볼 수 없다 — 무엇이 찍혔는지 짐작해 쓰지 말고 도구가 준 글만 옮긴다.")
    return "\n".join(out)


def result_text(res: Any, secrets: set[str] = frozenset(), show: Callable[[list[Any]], str] | None = None) -> str:
    """MCP 도구 결과 → 모델에게 줄 글. 실패(isError)는 글은 그대로 두고 실패 표시(Failed).
    show(이미지 블록들) = 화면에 붙이고 설명을 돌려주는 함수 (없으면 이미지는 글로만 알린다)."""
    parts: list[str] = []
    images: list[Any] = []
    for block in getattr(res, "content", None) or []:
        kind = getattr(block, "type", "")
        if kind == "text":
            parts.append(block.text)
        elif kind == "image":
            images.append(block)
        elif kind == "audio":
            parts.append("(소리 — 모델은 들을 수 없습니다)")
        elif kind == "resource":
            r = block.resource
            parts.append(getattr(r, "text", None) or f"(파일 {getattr(r, 'uri', '')} — 글이 아님)")
        elif kind == "resource_link":
            parts.append(f"(링크: {getattr(block, 'uri', '')})")
    if images:
        parts.append(show(images) if show else f"(이미지 {len(images)}장 — 모델은 볼 수 없습니다)")
    structured = getattr(res, "structured_content", None)
    if structured is not None and not any(p.strip() for p in parts):
        parts.append(json.dumps(structured, ensure_ascii=False, indent=1))
    text = "\n".join(parts).strip() or "(빈 결과)"
    for value in sorted(secrets, key=len, reverse=True):
        text = text.replace(value, "***")
    return Failed(text) if getattr(res, "is_error", False) else text


def _wrap(server: McpServer, t: Any) -> McpTool:
    ann = getattr(t, "annotations", None)
    read = bool(getattr(ann, "read_only_hint", False)) or t.name in server.read_tools
    desc = (t.description or getattr(t, "title", None) or t.name).strip()
    name = tool_name(server.name, t.name)
    return McpTool(name=name, description=desc, permission="read" if read else "send", fn=_unused, params=_NoArgs,
                   taints=True, server=server.name, remote=t.name, input_schema=_model_schema(t.input_schema),
                   approval=f"MCP 서버 '{server.title or server.name}' 의 도구 '{t.name}' — 데이터를 바꿀 수 있습니다 "
                            "(보낼 내용을 확인하세요)")


@dataclass
class ServerInfo:
    name: str
    title: str
    description: str
    instructions: str
    tools: list[str]


@dataclass
class Attached:
    tools: dict[str, McpTool] = field(default_factory=dict)
    problems: list[str] = field(default_factory=list)
    servers: list[ServerInfo] = field(default_factory=list)


def attach(settings: Settings, wanted_refs: list[str], cancel: threading.Event | None = None) -> Attached:
    """MCP 항목들(mcp__서버 · mcp__서버__도구)을 연결해 도구로. 안 되는 서버는 problems 에 한국어 이유를 남기고 건너뛴다."""
    wanted: dict[str, set[str] | None] = {}   # 서버 → 도구 이름들 (None = 전부)
    for ref in wanted_refs:
        server, one = split_ref(ref)
        if not one:
            wanted[server] = None
        elif wanted.get(server, set()) is not None:
            wanted.setdefault(server, set()).add(one)   # type: ignore[union-attr]
    out = Attached()
    for name, only in wanted.items():
        server = next((s for s in settings.mcp_servers if s.name == name), None)
        if server is None:
            out.problems.append(f"MCP 서버 '{name}' 가 등록돼 있지 않습니다 (관리 화면 '상태 · 연결' › MCP 서버) — 그 도구 없이 진행합니다")
            continue
        if not server.enabled:
            out.problems.append(f"MCP 서버 '{name}' 는 꺼져 있습니다 (관리 화면 '상태 · 연결' › MCP 서버에서 켠다) — 그 도구 없이 진행합니다")
            continue
        try:
            conn = hub.connect(launch_of(settings, server), cancel)
        except ConnectError as e:
            out.problems.append(f"MCP 서버 '{name}' 에 연결하지 못했습니다: {e}")
            continue
        picked = []
        for t in conn.tools:
            if only is not None and t.name not in only and tool_name(name, t.name) not in {tool_name(name, x) for x in only}:
                continue
            if len(out.tools) >= MAX_TOOLS:
                out.problems.append(f"MCP 도구가 많아 {MAX_TOOLS}개까지만 붙였습니다 — 용도에 'mcp__{name}__<도구>' 로 필요한 것만 고르세요")
                break
            tool = _wrap(server, t)
            out.tools[tool.name] = tool
            picked.append(t.name)
        if only:
            for miss in sorted(only - {t.name for t in conn.tools}):
                out.problems.append(f"MCP 서버 '{name}' 에 '{miss}' 도구가 없습니다")
        out.servers.append(ServerInfo(name=name, title=server.title, description=server.description,
                                      instructions=conn.instructions, tools=picked))
    return out


def tools_for(settings: Settings, wanted_refs: list[str]) -> tuple[dict[str, McpTool], list[str]]:
    a = attach(settings, wanted_refs)
    return a.tools, a.problems


def _listing(tools: list[Any], server: McpServer) -> list[dict[str, Any]]:
    return [{"name": t.name, "description": (t.description or "").strip(),
             "read": bool(getattr(t.annotations, "read_only_hint", False)) or t.name in server.read_tools} for t in tools]


def probe(settings: Settings, name: str) -> dict[str, Any]:
    """관리 화면 '연결 시험': 서버를 띄워(붙어) 도구 목록을 본다. 실패하면 error 에 이유."""
    server = next((s for s in settings.mcp_servers if s.name == name), None)
    if server is None:
        raise ValueError(f"등록되지 않은 MCP 서버입니다: {name}")
    try:
        conn = hub.connect(launch_of(settings, server))
    except ConnectError as e:
        return {"ok": False, "error": str(e), "tools": [], "server": None, "instructions": ""}
    info = conn.server_info
    return {"ok": True, "error": "", "instructions": conn.instructions,
            "server": {"name": getattr(info, "name", ""), "version": getattr(info, "version", "")} if info else None,
            "tools": _listing(conn.tools, server)}


def section(attached: Attached | None, pending_refs: list[str]) -> str:
    """시스템 지침의 'MCP 서버' 조각. 연결 전(미리보기 · CLI 지침)에는 서버 이름만."""
    if attached is None:
        names = sorted({split_ref(r)[0] for r in pending_refs})
        return ("MCP 서버의 도구를 쓴다 (도구 이름: mcp__<서버>__<도구>, 데이터를 바꾸는 도구는 실행 전에 사용자 승인): "
                + ", ".join(names)) if names else ""
    lines = []
    for s in attached.servers:
        head = f"- {s.name}" + (f" ({s.title})" if s.title else "") + (f": {s.description}" if s.description else "")
        lines.append(f"{head} — 도구 {len(s.tools)}개")
        if s.instructions.strip():
            text = " ".join(s.instructions.split())
            lines.append("  서버 안내: " + (text[:INSTRUCTIONS_CHARS] + "…" if len(text) > INSTRUCTIONS_CHARS else text))
    lines += [f"- (못 씀) {p}" for p in attached.problems]
    if not lines:
        return ""
    return ("MCP 서버의 도구 (이름: mcp__<서버>__<도구>). 데이터를 바꾸는 도구는 실행 전에 사용자 승인 창이 뜬다. "
            "못 쓰는 서버의 일은 하지 말고 사용자에게 그 이유를 알린다.\n" + "\n".join(lines))


# ───────────────────────── CLI 엔진 (Claude Code · Codex · Gemini) 에도 같은 서버

@dataclass
class CliPlan:
    launches: list[Launch] = field(default_factory=list)
    read_tools: list[str] = field(default_factory=list)   # mcp__서버__도구 — Claude Code 에서 묻지 않고 실행할 읽기 도구
    problems: list[str] = field(default_factory=list)


def cli_plan(settings: Settings, names: list[str]) -> CliPlan:
    """CLI 대화에 붙일 MCP 서버. 우리 쪽에서 한 번 붙어 서버가 살아 있는지 · 어느 도구가 읽기인지 확인하고, 띄울 값을 넘긴다."""
    if not names:
        return CliPlan()
    a = attach(settings, [f"{PREFIX}{n}" for n in names])
    plan = CliPlan(read_tools=sorted(n for n, t in a.tools.items() if t.permission == "read"), problems=list(a.problems))
    for info in a.servers:
        server = next(s for s in settings.mcp_servers if s.name == info.name)
        plan.launches.append(launch_of(settings, server))
    return plan


def claude_spec(launch: Launch) -> dict[str, Any]:
    """claude-agent-sdk 의 mcp_servers 항목 (Claude Code 도 도구 이름이 mcp__<서버>__<도구> 로 같다)."""
    if launch.server.transport == "http":
        return {"type": "http", "url": launch.url, "headers": dict(launch.headers)}
    return {"type": "stdio", "command": launch.command, "args": list(launch.args), "env": dict(launch.env)}


def acp_spec(launch: Launch) -> dict[str, Any]:
    """ACP(Gemini · Antigravity) session/new 의 mcpServers 항목."""
    name = launch.server.name
    if launch.server.transport == "http":
        return {"type": "http", "name": name, "url": launch.url,
                "headers": [{"name": k, "value": v} for k, v in launch.headers.items()]}
    return {"name": name, "command": launch.command, "args": list(launch.args),
            "env": [{"name": k, "value": v} for k, v in launch.env.items()]}


def codex_config(launch: Launch) -> dict[str, Any]:
    """Codex app-server thread/start 의 config 덮어쓰기 (config.toml 의 [mcp_servers.<이름>] 를 '-c' 처럼 점 경로로)."""
    key = f"mcp_servers.{launch.server.name}"
    out: dict[str, Any] = {f"{key}.tool_timeout_sec": float(launch.server.timeout), f"{key}.startup_timeout_sec": float(CONNECT_TIMEOUT)}
    if launch.server.transport == "http":
        out[f"{key}.url"] = launch.url
        if launch.headers:
            out[f"{key}.http_headers"] = dict(launch.headers)
    else:
        out.update({f"{key}.command": launch.command, f"{key}.args": list(launch.args), f"{key}.env": dict(launch.env)})
        if launch.cwd:
            out[f"{key}.cwd"] = launch.cwd
    return out
