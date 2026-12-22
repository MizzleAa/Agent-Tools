"""MCP 클라이언트 (agent/mcp.py): 에이전트가 MCP 서버의 도구를 빌려 쓰는 쪽(바깥쪽).

가짜 MCP 서버(tests/fake_mcp_server.py)를 진짜 프로세스로 띄워 stdio 로 붙는다 — 사내 시스템 없이 같은 길을 시험한다.
"""
from __future__ import annotations

import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest
import yaml

from agent import config, harness, image_store, mcp
from agent.config import ApiEndpoint, Auth, McpServer
from agent.events import ApprovalRequested, Images, Note, ToolResult
from agent.loop import Agent
from agent.profiles import Profile
from agent.tools.base import Failed, ToolError
from tests.conftest import FakeLLM, call, reply

FAKE = str(Path(__file__).with_name("fake_mcp_server.py"))


@pytest.fixture(autouse=True)
def _fresh_hub():
    yield
    mcp.hub.close_all()


def fake(**kw) -> McpServer:
    return McpServer(name=kw.pop("name", "fake"), title="가짜", command="python", args=[FAKE], **kw)


def test_tools_from_stdio_server(settings):
    settings.mcp_servers = [fake()]
    tools, problems = mcp.tools_for(settings, ["mcp__fake"])
    assert problems == []
    assert {"mcp__fake__count_items", "mcp__fake__make_item", "mcp__fake__echo_env"} <= set(tools)
    assert tools["mcp__fake__count_items"].permission == "read"      # 서버가 readOnlyHint 를 줬다
    assert tools["mcp__fake__make_item"].permission == "send"        # 안 줬으면 바꾸는 도구 = 승인
    schema = tools["mcp__fake__count_items"].schema()["function"]
    assert schema["name"] == "mcp__fake__count_items" and "개수" in schema["description"]
    params = schema["parameters"]
    assert params["type"] == "object" and params["required"] == ["kind"]
    assert "title" not in params and "title" not in params["properties"]["kind"]   # 소형 모델용으로 짧게


def test_single_tool_ref_and_read_tools_override(settings):
    settings.mcp_servers = [fake(read_tools=["make_item"])]
    tools, _ = mcp.tools_for(settings, ["mcp__fake__make_item"])
    assert list(tools) == ["mcp__fake__make_item"]
    assert tools["mcp__fake__make_item"].permission == "read"


def test_call_returns_text_and_errors_are_failed(settings, ctx):
    settings.mcp_servers = [fake()]
    tools, _ = mcp.tools_for(settings, ["mcp__fake"])
    assert tools["mcp__fake__count_items"].call(ctx, {"kind": "사과", "limit": 2}) == "사과: 2개"
    out = tools["mcp__fake__fail_item"].call(ctx, {"reason": "재고 없음"})
    assert isinstance(out, Failed) and "재고 없음" in out
    with pytest.raises(ToolError, match="kind"):   # 스키마에 맞지 않는 인자는 서버에 보내지 않는다
        tools["mcp__fake__count_items"].call(ctx, {"limit": 1})


def test_secret_env_is_passed_but_masked(settings, ctx, monkeypatch):
    monkeypatch.setenv("FAKE_MCP_TOKEN", "tok-12345-secret")
    settings.mcp_servers = [fake(env={"MY_TOKEN": "${secret:FAKE_MCP_TOKEN}", "PLAIN": "그냥 값"})]
    tools, problems = mcp.tools_for(settings, ["mcp__fake"])
    assert problems == []
    echo = tools["mcp__fake__echo_env"]
    assert echo.call(ctx, {"name": "PLAIN"}) == "PLAIN=그냥 값"
    out = echo.call(ctx, {"name": "MY_TOKEN"})
    assert "tok-12345-secret" not in out and "***" in out      # 서버가 되돌려 보내도 모델에게는 가린다


@pytest.mark.skipif(sys.platform != "win32", reason="Windows 글꼴 폴더")
def test_server_can_find_the_windows_fonts(settings, ctx):
    """MCP SDK 는 환경변수를 조금만 물려준다 — WINDIR 이 없으면 Pillow 가 글꼴을 못 찾아 한글 이름표가 네모로 나온다."""
    settings.mcp_servers = [fake()]
    echo = mcp.tools_for(settings, ["mcp__fake__echo_env"])[0]["mcp__fake__echo_env"]
    assert (Path(echo.call(ctx, {"name": "WINDIR"}).partition("=")[2]) / "Fonts").is_dir()


def test_images_go_to_the_chat_and_only_words_to_the_model(settings, ctx):
    settings.mcp_servers = [fake()]
    tool = mcp.tools_for(settings, ["mcp__fake__show_items"])[0]["mcp__fake__show_items"]
    out = tool.call(ctx, {"count": 2})
    assert "| 사과 | 3 |" in out and "이미지 2장을 대화 화면에 붙였습니다 (사진 1.png, 사진 2.png)" in out
    assert "iVBOR" not in out and "짐작해 쓰지 말고" in out            # base64 는 모델에게 가지 않는다
    shown = ctx.memo["images_new"]
    assert [(e["label"], e["ok"], e["format"], e["width"], e["api"], e["path"]) for e in shown] == [
        ("사진 1.png", True, "png", 40, "MCP 가짜", "show_items"), ("사진 2.png", True, "png", 41, "MCP 가짜", "show_items")]
    assert (ctx.run_dir / "images" / "1.orig.png").read_bytes()[:4] == b"\x89PNG"
    # 같은 그림은 또 붙이지 않는다 · 이미지가 아닌 데이터는 화면에 실패로
    again = tool.call(ctx, {"count": 3, "broken": True})
    assert "이미지 1장을 대화 화면에 붙였습니다 (사진 3.png)" in again and "2장은 이미 대화 화면에 붙어 있어" in again
    assert len(ctx.memo["images"]) == 4 and ctx.memo["images"][-1]["ok"] is False and "이미지가 아닌 데이터" in again


def test_images_over_the_limit_are_said_not_shown(settings, ctx):
    settings.mcp_servers = [fake()]
    ctx.memo["images"] = [{"id": n + 1, "ok": True} for n in range(image_store.MAX_PER_RUN - 1)]
    tool = mcp.tools_for(settings, ["mcp__fake__show_items"])[0]["mcp__fake__show_items"]
    out = tool.call(ctx, {"count": 3})
    assert "이미지 1장을 대화 화면에 붙였습니다" in out and "이미지 2장은 한 실행에서" in out
    assert len(ctx.memo["images"]) == image_store.MAX_PER_RUN


def test_missing_secret_is_a_problem_not_a_crash(settings):
    settings.mcp_servers = [fake(env={"MY_TOKEN": "${secret:NOT_SAVED_ANYWHERE_123}"})]
    tools, problems = mcp.tools_for(settings, ["mcp__fake"])
    assert tools == {} and "NOT_SAVED_ANYWHERE_123" in problems[0]


def test_api_link_passes_address_and_account(settings, ctx, monkeypatch):
    monkeypatch.setenv("DS_USER", "kimdev")
    monkeypatch.setenv("DS_PASS", "pw-9999")
    settings.apis = [ApiEndpoint(name="datasetapi", base_url="http://10.1.2.3:20000",
                                 auth=Auth(kind="login", login_url="http://10.1.2.3:19900/auth/login",
                                           username_secret="DS_USER", password_secret="DS_PASS"))]
    settings.mcp_servers = [fake(api="datasetapi")]
    tools, problems = mcp.tools_for(settings, ["mcp__fake"])
    assert problems == []
    echo = tools["mcp__fake__echo_env"]
    assert echo.call(ctx, {"name": "API_BASE_URL"}) == "API_BASE_URL=http://10.1.2.3:20000"
    assert echo.call(ctx, {"name": "API_LOGIN_URL"}) == "API_LOGIN_URL=http://10.1.2.3:19900/auth/login"
    assert echo.call(ctx, {"name": "API_USERNAME"}) == "API_USERNAME=kimdev"   # 아이디는 활동 결과에 사람 이름으로 나와 가리지 않는다
    assert "pw-9999" not in echo.call(ctx, {"name": "API_PASSWORD"})


def test_api_link_without_account_is_reported(settings):
    settings.apis = [ApiEndpoint(name="datasetapi", base_url="http://10.1.2.3:20000",
                                 auth=Auth(kind="login", login_url="http://10.1.2.3:19900/auth/login",
                                           username_secret="NO_USER_X", password_secret="NO_PASS_X"))]
    settings.mcp_servers = [fake(api="datasetapi")]
    tools, problems = mcp.tools_for(settings, ["mcp__fake"])
    assert tools == {} and "datasetapi" in problems[0] and "계정" in problems[0]


def test_unknown_disabled_and_broken_servers_are_problems(settings):
    settings.mcp_servers = [fake(name="off", enabled=False), McpServer(name="broken", command="no-such-program-xyz")]
    tools, problems = mcp.tools_for(settings, ["mcp__nope", "mcp__off", "mcp__broken", "mcp__fake"])
    assert tools == {}
    text = "\n".join(problems)
    assert "'nope'" in text and "꺼져" in text and "'broken'" in text


def test_timeout_and_reconnect_after_crash(settings, ctx):
    settings.mcp_servers = [fake(timeout=1)]
    tools, _ = mcp.tools_for(settings, ["mcp__fake"])
    with pytest.raises(ToolError, match="시간"):
        tools["mcp__fake__slow_item"].call(ctx, {"seconds": 5})
    with pytest.raises(ToolError):
        tools["mcp__fake__crash_item"].call(ctx, {})
    assert tools["mcp__fake__count_items"].call(ctx, {"kind": "배"}) == "배: 3개"   # 죽은 서버는 다시 띄워 붙는다


def test_cancel_stops_waiting(settings, ctx):
    settings.mcp_servers = [fake()]
    tools, _ = mcp.tools_for(settings, ["mcp__fake"])
    ctx.cancel.set()
    t0 = time.monotonic()
    with pytest.raises(ToolError, match="중지"):
        tools["mcp__fake__slow_item"].call(ctx, {"seconds": 20})
    assert time.monotonic() - t0 < 5


def test_missing_package_is_explained(settings, monkeypatch):
    monkeypatch.setattr(mcp, "installed", lambda: False)
    settings.mcp_servers = [fake()]
    tools, problems = mcp.tools_for(settings, ["mcp__fake"])
    assert tools == {} and "requirements.txt" in problems[0]


def test_connections_file_mcp_servers_are_loaded(tmp_path, monkeypatch):
    f = tmp_path / "connections.yaml"
    f.write_text(yaml.safe_dump({"mcp_servers": [{"name": "dl", "command": "python", "args": ["s.py"], "api": "x"}]}),
                 encoding="utf-8")
    monkeypatch.setattr(config, "CONNECTIONS_FILE", f)
    s = config.load_settings(tmp_path / "없는_settings.yaml")
    assert [(m.name, m.api, m.managed) for m in s.mcp_servers] == [("dl", "x", True)]


# ───────────────────────── 루프 · 하네스 · 용도

def run(agent, task="작업"):
    return list(agent.run(task))


def test_agent_uses_mcp_tools_and_asks_before_changes(settings):
    settings.mcp_servers = [fake()]
    profile = Profile(name="t", system_prompt="테스트", tools=["mcp__fake", "read_file"])
    llm = FakeLLM([reply(call("mcp__fake__count_items", kind="사과"), call("mcp__fake__make_item", name="상자")),
                   reply(content="사과 3개를 셌고, 상자는 승인이 안 나서 못 만들었습니다")])
    asked: list[ApprovalRequested] = []
    events = run(Agent(settings, profile, llm=llm, approver=lambda r: asked.append(r) or False))
    results = [e for e in events if isinstance(e, ToolResult)]
    assert results[0].ok and "사과: 3개" in results[0].output
    assert [r.name for r in asked] == ["mcp__fake__make_item"] and "MCP" in asked[0].reason
    assert not results[1].ok
    system = llm.calls[0]["messages"][0]["content"]
    assert "mcp__fake__count_items" in {t["function"]["name"] for t in llm.calls[0]["tools"]}
    assert "가짜 서버 안내" in system           # 서버가 준 안내가 시스템 지침에 들어간다


def test_run_shows_mcp_images_as_an_event(settings):
    settings.mcp_servers = [fake()]
    llm = FakeLLM([reply(call("mcp__fake__show_items", count=2)), reply(content="사과 사진 2장을 붙였습니다")])
    events = run(Agent(settings, Profile(name="t", system_prompt="테스트", tools=["mcp__fake"]), llm=llm), "사과 사진 보여 줘")
    images = [e for e in events if isinstance(e, Images)]
    assert len(images) == 1 and [i["label"] for i in images[0].items] == ["사진 1.png", "사진 2.png"]
    assert "iVBOR" not in str(llm.calls[1]["messages"]) and "iVBOR" not in str([e.to_dict() for e in events])


def test_read_only_request_hides_changing_mcp_tools(settings):
    settings.mcp_servers = [fake()]
    profile = Profile(name="t", system_prompt="테스트", tools=["mcp__fake"])
    llm = FakeLLM([reply(content="조회만 했습니다")])
    run(Agent(settings, profile, llm=llm), "사과 개수만 세 줘. 아무것도 바꾸지 말고 조회만 해")
    names = {t["function"]["name"] for t in llm.calls[0]["tools"]}
    assert "mcp__fake__count_items" in names and "mcp__fake__make_item" not in names


def test_problem_becomes_note_and_run_continues(settings):
    profile = Profile(name="t", system_prompt="테스트", tools=["mcp__ghost", "read_file"])
    events = run(Agent(settings, profile, llm=FakeLLM([reply(content="끝")])))
    notes = [e for e in events if isinstance(e, Note) and e.kind == "mcp"]
    assert notes and "'ghost'" in notes[0].message
    assert events[-1].status == "done"


def test_harness_mcp_servers_attach_to_runs(settings):
    harness.create_scope("proj", "프로젝트", "project")
    agent_md = harness.root("proj") / "AGENT.md"
    meta, body = harness.split_front(agent_md.read_text(encoding="utf-8"))
    agent_md.write_text(harness.join_front({**meta, "mcp": ["fake"]}, body), encoding="utf-8")
    assert harness.mcp_names(["", "proj"]) == ["fake"]
    settings.mcp_servers = [fake()]
    settings.harness = "proj"
    llm = FakeLLM([reply(content="끝")])
    run(Agent(settings, Profile(name="t", system_prompt="테스트", tools=["read_file"]), llm=llm))
    assert "mcp__fake__count_items" in {t["function"]["name"] for t in llm.calls[0]["tools"]}


def test_role_file_keeps_mcp_tools():
    text = "---\nname: ds\ntools: [mcp__dldata, mcp__other__one_tool, Read]\n---\n데이터셋 담당\n"
    assert harness.role_profile("ds", text)["tools"] == ["mcp__dldata", "mcp__other__one_tool", "read_file"]
    harness._check_role("ds", text)   # 모르는 도구라고 막지 않는다


# ───────────────────────── Streamable HTTP

def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_http_transport(settings, ctx):
    port = _free_port()
    proc = subprocess.Popen([sys.executable, FAKE, "http", str(port)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(100):   # 서버가 뜰 때까지
            with socket.socket() as s:
                if s.connect_ex(("127.0.0.1", port)) == 0:
                    break
            time.sleep(0.1)
        settings.mcp_servers = [McpServer(name="web", transport="http", url=f"http://127.0.0.1:{port}/mcp")]
        tools, problems = mcp.tools_for(settings, ["mcp__web"])
        assert problems == []
        assert tools["mcp__web__count_items"].call(ctx, {"kind": "귤"}) == "귤: 3개"
    finally:
        mcp.hub.close_all()
        proc.kill()
