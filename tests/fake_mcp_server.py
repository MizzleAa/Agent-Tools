"""테스트용 가짜 MCP 서버 (stdio). tests/test_mcp.py 가 `python fake_mcp_server.py` 로 띄운다.

진짜 사내 시스템 없이 MCP 클라이언트(agent/mcp.py)를 시험한다: 읽기 도구 · 바꾸는 도구 · 실패 · 느린 도구 · 환경변수 · 이미지.
'http <포트>' 로 띄우면 Streamable HTTP 서버가 된다.
"""
from __future__ import annotations

import base64
import os
import struct
import sys
import time
import zlib

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ImageContent, TextContent, ToolAnnotations

READ = ToolAnnotations(readOnlyHint=True)
server = MCPServer("fake", instructions="가짜 서버 안내: 개수를 세고 물건을 만든다.")
made: list[str] = []


@server.tool(annotations=READ)
def count_items(kind: str, limit: int = 10) -> str:
    """물건 개수를 센다 (조회만)."""
    return f"{kind}: {min(limit, 3)}개"


@server.tool(annotations=READ)
def echo_env(name: str) -> str:
    """서버가 받은 환경변수 하나를 돌려준다 (시험용)."""
    return f"{name}={os.environ.get(name, '(없음)')}"


def png(width: int, height: int, shade: int) -> str:
    """단색 PNG (base64)."""
    def chunk(kind: bytes, body: bytes) -> bytes:
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))
    raw = (b"\x00" + bytes([shade]) * width) * height
    data = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0)) \
        + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")
    return base64.b64encode(data).decode()


@server.tool(annotations=READ, structured_output=False)
def show_items(count: int = 2, broken: bool = False) -> list:
    """물건 사진을 보여 준다 (글 + 이미지). broken 이면 이미지가 아닌 데이터가 하나 섞인다."""
    out: list = [TextContent(type="text", text="| 이름 | 수 |\n|---|---|\n| 사과 | 3 |")]
    out += [ImageContent(type="image", data=png(40 + i, 30, 60 + i), mime_type="image/png", _meta={"title": f"사진 {i + 1}.png"})
            for i in range(count)]
    if broken:
        out.append(ImageContent(type="image", data=base64.b64encode(b"not an image").decode(), mime_type="image/png"))
    return out


@server.tool()
def make_item(name: str) -> str:
    """물건을 만든다 (데이터를 바꾼다)."""
    made.append(name)
    return f"만듦: {name} (지금까지 {len(made)}개)"


@server.tool(annotations=READ)
def fail_item(reason: str = "없음") -> str:
    """항상 실패한다."""
    raise ToolError(f"실패했습니다: {reason}")


@server.tool(annotations=READ)
def slow_item(seconds: float = 3) -> str:
    """seconds 초 걸린다."""
    time.sleep(seconds)
    return "느린 결과"


@server.tool(annotations=READ)
def crash_item() -> str:
    """서버 프로세스를 끝낸다 (다시 붙는지 시험)."""
    os._exit(3)


if __name__ == "__main__":
    if sys.argv[1:2] == ["http"]:
        server.run("streamable-http", host="127.0.0.1", port=int(sys.argv[2]))
    else:
        server.run("stdio")
