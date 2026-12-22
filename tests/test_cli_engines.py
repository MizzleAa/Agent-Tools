"""CLI 엔진 Codex · Gemini (agent/claude_code/engines.py): 가짜 CLI(tests/fake_engine_cli.py)로 진짜 CLI · 로그인 없이
같은 지침(설정 · 프롬프트 + 하네스) 붙이기 · 스트리밍 · 승인 패널 · 기록 · 재개 · 권한 모드를 API 로 시험한다."""
from __future__ import annotations

import asyncio
import base64
import json
import sys
import time
from pathlib import Path

import pytest

pytest.importorskip("claude_agent_sdk")

from agent import harness  # noqa: E402
from agent.claude_code import engines  # noqa: E402
from tests.test_claude_code import B, cc, project  # noqa: E402,F401  (cc 는 fixture)

FAKE = Path(__file__).with_name("fake_engine_cli.py")


@pytest.fixture
def fake(tmp_path, monkeypatch):
    logf = tmp_path / "fake.log"
    monkeypatch.setenv("FAKE_ENGINE_LOG", str(logf))
    home = tmp_path / "ghome"
    (home / ".gemini").mkdir(parents=True)
    (home / ".gemini" / "oauth_creds.json").write_text("{}", encoding="utf-8")   # 로그인한 것으로
    monkeypatch.setenv("GEMINI_CLI_HOME", str(home))
    from agent import config   # 이 PC 의 secrets.yaml 에 Gemini API 키가 있어도 읽지 않게
    monkeypatch.setattr(config, "SECRETS_FILE", tmp_path / "secrets.yaml")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setattr(engines, "locate", lambda engine, override="": engines.EngineCli(
        engine, True, [sys.executable, str(FAKE)], str(FAKE), "시험", "0.0"))
    harness.root().mkdir(parents=True, exist_ok=True)
    (harness.root() / "AGENT.md").write_text("공통 규칙 ABC-9\n", encoding="utf-8")

    def entries(kind: str | None = None) -> list:
        if not logf.is_file():
            return []
        rows = [json.loads(x) for x in logf.read_text(encoding="utf-8").splitlines() if x.strip()]
        return [r["data"] for r in rows if kind is None or r["kind"] == kind]
    return entries


def wait(c, sid: str, pred, timeout: float = 30):
    end, s = time.time() + timeout, None
    while time.time() < end:
        s = c.get(f"{B}/sessions/{sid}").json()
        if pred(s):
            return s
        time.sleep(0.1)
    raise AssertionError(f"기다린 상태가 오지 않음: {s}")


def history(c, sid: str) -> list[dict]:
    return c.get(f"{B}/sessions/{sid}/messages").json()["messages"]


def pending(c, sid: str) -> dict:
    return c.get(f"{B}/sessions/{sid}/snapshot").json()["pending"][0]


def test_codex_driver_instructions_approval_history_resume(cc, fake, tmp_path):  # noqa: F811
    pid = project(cc, tmp_path / "p")
    s = cc.post(f"{B}/projects/{pid}/sessions", json={"engine": "codex", "profile": "coder", "effort": "low"}).json()
    assert s["engine"] == "codex" and s["model"] is None
    sid = s["id"]
    assert cc.post(f"{B}/sessions/{sid}/messages", json={"text": "echo 해줘", "attachments": []}).status_code == 200
    wait(cc, sid, lambda x: x["status"] == "WAITING_FOR_PERMISSION")
    p = pending(cc, sid)
    assert p["tool_name"] == "Bash" and p["input"]["command"] == "echo hello"     # PowerShell 감싸기를 벗겨 보여 준다
    assert cc.post(f"{B}/sessions/{sid}/permissions/{p['id']}", json={"behavior": "allow"}).status_code == 200
    done = wait(cc, sid, lambda x: x["status"] in ("COMPLETED", "ERROR"))
    assert done["status"] == "COMPLETED" and done["claude_session_id"] == "thr-fake-1" and done["has_transcript"]
    start = fake("thread/start")[0]
    assert "ABC-9" in start["developerInstructions"] and "Codex 에서는" in start["developerInstructions"]
    assert start["approvalPolicy"] == "untrusted" and start["approvalsReviewer"] == "user" and start["config"]["model_reasoning_effort"] == "low"
    assert fake("turn/start")[0]["effort"] == "low" and fake("decision") == ["accept"]
    msgs = history(cc, sid)
    assert [m["kind"] for m in msgs] == ["prompt", "assistant", "assistant", "tool_results", "assistant"]
    assert msgs[0]["blocks"][0]["text"] == "echo 해줘" and msgs[1]["blocks"][0]["type"] == "thinking"
    assert msgs[2]["blocks"][0]["name"] == "Bash" and msgs[3]["blocks"][0]["content"].startswith("hello")
    assert msgs[4]["blocks"][0]["text"] == "다 했습니다"
    # 프로세스를 닫고 다시 보내면 같은 스레드를 이어받는다 (지침도 다시)
    assert cc.post(f"{B}/sessions/{sid}/process/stop").status_code == 200
    cc.post(f"{B}/sessions/{sid}/messages", json={"text": "다시", "attachments": []})
    p = pending(cc, wait(cc, sid, lambda x: x["status"] == "WAITING_FOR_PERMISSION")["id"])
    cc.post(f"{B}/sessions/{sid}/permissions/{p['id']}", json={"behavior": "deny"})
    wait(cc, sid, lambda x: x["status"] == "COMPLETED")
    resumed = fake("thread/resume")[0]
    assert resumed["threadId"] == "thr-fake-1" and resumed["excludeTurns"] and "ABC-9" in resumed["developerInstructions"]
    assert fake("decision")[-1] == "decline" and "거부" in history(cc, sid)[-2]["blocks"][0]["content"]
    # plan 모드: 실행·고치기는 묻지 않고 거절
    cc.patch(f"{B}/sessions/{sid}", json={"permission_mode": "plan"})
    cc.post(f"{B}/sessions/{sid}/messages", json={"text": "또", "attachments": []})
    wait(cc, sid, lambda x: x["status"] == "COMPLETED" and len(fake("decision")) == 3)
    assert fake("decision")[-1] == "decline"
    cc.post(f"{B}/sessions/{sid}/process/stop")


def test_gemini_driver_instructions_once_permission_modes_and_load(cc, fake, tmp_path):  # noqa: F811
    pid = project(cc, tmp_path / "p")
    sid = cc.post(f"{B}/projects/{pid}/sessions", json={"engine": "gemini", "profile": "coder"}).json()["id"]
    cc.post(f"{B}/sessions/{sid}/messages", json={"text": "파일 만들어", "attachments": []})
    wait(cc, sid, lambda x: x["status"] == "WAITING_FOR_PERMISSION")
    p = pending(cc, sid)
    assert p["tool_name"] == "Write" and p["input"] == {"file_path": "a.txt", "content": "hi"}
    cc.post(f"{B}/sessions/{sid}/permissions/{p['id']}", json={"behavior": "deny"})
    done = wait(cc, sid, lambda x: x["status"] in ("COMPLETED", "ERROR"))
    assert done["status"] == "COMPLETED" and done["claude_session_id"] == "gs-fake-1"
    assert fake("permission")[0]["outcome"] == {"outcome": "selected", "optionId": "cancel"}   # '항상 허용'은 고르지 않는다
    first = fake("session/prompt")[0]["prompt"][0]["text"]
    assert first.startswith("<agent-server-instructions>") and "ABC-9" in first and "google_web_search" in first
    assert first.endswith("파일 만들어")
    msgs = history(cc, sid)
    texts = [b.get("text") for m in msgs for b in m["blocks"] if b["type"] == "text"]
    assert msgs[0]["blocks"][0]["text"] == "파일 만들어"                       # 화면 기록에는 지침을 붙이지 않은 요청
    assert "파일을 만듭니다" in texts and "끝" in texts and not any("MODE_UPDATE" in (t or "") for t in texts)
    assert any(b["type"] == "tool_result" and b["is_error"] for m in msgs for b in m["blocks"])
    # acceptEdits: 파일 고치기는 묻지 않고 허용, 지침은 첫 요청에만
    cc.patch(f"{B}/sessions/{sid}", json={"permission_mode": "acceptEdits"})
    cc.post(f"{B}/sessions/{sid}/messages", json={"text": "한 번 더", "attachments": []})
    wait(cc, sid, lambda x: x["status"] == "COMPLETED" and len(fake("permission")) == 2)
    assert fake("permission")[-1]["outcome"]["optionId"] == "proceed_once"
    assert not fake("session/prompt")[1]["prompt"][0]["text"].startswith("<agent-server")
    # 다시 띄우면 session/load 로 이어받고, 다시 흘러온 옛 기록은 화면 기록에 넣지 않는다
    cc.post(f"{B}/sessions/{sid}/process/stop")
    n = len(history(cc, sid))
    assert cc.post(f"{B}/sessions/{sid}/process/start", json={"force": False}).status_code == 200
    assert fake("session/load")[0]["sessionId"] == "gs-fake-1" and len(history(cc, sid)) == n
    cc.post(f"{B}/sessions/{sid}/process/stop")


def test_engine_status_and_errors(cc, fake, tmp_path, monkeypatch):  # noqa: F811
    st = cc.get(f"{B}/status").json()
    by = {e["engine"]: e for e in st["engines"]}
    assert by["codex"]["installed"] and by["codex"]["logged_in"] and by["codex"]["account"] == "t@example.com"
    assert by["codex"]["models"][0]["id"] == "gpt-fake" and by["gemini"]["logged_in"]
    pid = project(cc, tmp_path / "p")
    assert cc.post(f"{B}/projects/{pid}/sessions", json={"engine": "nope"}).status_code == 422
    # 로그인 안 된 Gemini 는 시작하지 않고 알린다
    monkeypatch.setenv("GEMINI_CLI_HOME", str(tmp_path / "empty"))
    sid = cc.post(f"{B}/projects/{pid}/sessions", json={"engine": "gemini"}).json()["id"]
    r = cc.post(f"{B}/sessions/{sid}/process/start", json={"force": False})
    assert r.status_code == 409 and "로그인" in r.json()["detail"]
    # 폐쇄망 스위치면 엔진도 막힌다
    from agent import accounts
    acc = accounts.load_access().model_copy(update={"offline": True})
    monkeypatch.setattr(accounts, "load_access", lambda: acc)
    sid2 = cc.post(f"{B}/projects/{pid}/sessions", json={"engine": "codex"}).json()["id"]
    assert cc.post(f"{B}/sessions/{sid2}/process/start", json={"force": False}).status_code == 409
    assert cc.post(f"{B}/engines/codex/login").status_code == 409


def test_codex_command_and_patch_shapes():
    assert engines._codex_command('"C:\\x\\powershell.exe" -Command \'Get-ChildItem\'') == "Get-ChildItem"
    assert engines._codex_command(["git", "status"]) == "git status"
    assert engines._codex_patch([{"path": "a.py", "kind": {"type": "add"}, "diff": "x"}]) == ("Write", {"file_path": "a.py", "content": "x"})
    name, inp = engines._codex_patch([{"path": "a.py", "kind": {"type": "update", "move_path": None}, "diff": "@@ -1 +1 @@"}])
    assert name == "Patch" and inp["changes"][0]["kind"] == "update"
    assert engines._gemini_tool({"kind": "execute", "title": "ls"})[::2] == ("Bash", "command")


def test_gemini_slash_commands_and_first_message_command(cc, fake, tmp_path):  # noqa: F811
    """Gemini 가 알려 준 '/' 명령을 목록으로, 첫 메시지가 '/' 명령이면 지침을 앞에 붙이지 않고 다음 메시지에 붙인다."""
    pid = project(cc, tmp_path / "p")
    sid = cc.post(f"{B}/projects/{pid}/sessions", json={"engine": "gemini", "profile": "coder"}).json()["id"]
    cc.post(f"{B}/sessions/{sid}/messages", json={"text": "/memory show", "attachments": []})
    p = pending(cc, wait(cc, sid, lambda x: x["status"] == "WAITING_FOR_PERMISSION")["id"])
    cc.post(f"{B}/sessions/{sid}/permissions/{p['id']}", json={"behavior": "deny"})
    wait(cc, sid, lambda x: x["status"] == "COMPLETED")
    assert fake("session/prompt")[0]["prompt"][0]["text"] == "/memory show"
    got = cc.get(f"{B}/commands", params={"session_id": sid}).json()
    assert got["engine"] == "gemini" and got["source"] == "session"
    assert [(c["name"], c["hint"]) for c in got["commands"]] == [("memory", ""), ("restore", "<checkpoint>")]
    cc.post(f"{B}/sessions/{sid}/messages", json={"text": "파일 만들어", "attachments": []})
    p = pending(cc, wait(cc, sid, lambda x: x["status"] == "WAITING_FOR_PERMISSION")["id"])
    cc.post(f"{B}/sessions/{sid}/permissions/{p['id']}", json={"behavior": "deny"})
    wait(cc, sid, lambda x: x["status"] == "COMPLETED" and len(fake("session/prompt")) == 2)
    second = fake("session/prompt")[1]["prompt"][0]["text"]
    assert second.startswith("<agent-server-instructions>") and "ABC-9" in second and second.endswith("파일 만들어")
    cc.post(f"{B}/sessions/{sid}/process/stop")
    assert cc.get(f"{B}/commands", params={"engine": "gemini"}).json()["source"] == "cache"


def test_mcp_servers_reach_cli_engines(cc, fake, tmp_path, monkeypatch):  # noqa: F811
    """하네스가 부른 MCP 서버를 CLI 대화에도 붙인다 — Gemini(ACP) 는 session/new 의 mcpServers, Codex 는 thread/start 의 config."""
    import yaml
    from agent import config, mcp
    fake_mcp = Path(__file__).with_name("fake_mcp_server.py")
    conn = tmp_path / "connections.yaml"
    conn.write_text(yaml.safe_dump({"mcp_servers": [{"name": "fake", "command": "python", "args": [str(fake_mcp)],
                                                     "env": {"MODE": "시험"}}]}, allow_unicode=True), encoding="utf-8")
    monkeypatch.setattr(config, "CONNECTIONS_FILE", conn)
    harness.create_scope("proj", "프로젝트", "project")
    f = harness.root("proj") / "AGENT.md"
    meta, body = harness.split_front(f.read_text(encoding="utf-8"))
    f.write_text(harness.join_front({**meta, "mcp": ["fake", "ghost"]}, body), encoding="utf-8")
    pid = project(cc, tmp_path / "p")
    try:
        sid = cc.post(f"{B}/projects/{pid}/sessions", json={"engine": "gemini", "profile": "coder", "harness": "proj"}).json()["id"]
        assert cc.post(f"{B}/sessions/{sid}/process/start", json={"force": False}).status_code == 200
        servers = fake("session/new")[0]["mcpServers"]
        assert [s["name"] for s in servers] == ["fake"]                     # 등록 안 된 ghost 는 빠진다 (알림으로 알린다)
        assert servers[0]["command"] == sys.executable and servers[0]["args"] == [str(fake_mcp)]
        assert {"name": "MODE", "value": "시험"} in servers[0]["env"]
        cc.post(f"{B}/sessions/{sid}/process/stop")
        sid2 = cc.post(f"{B}/projects/{pid}/sessions", json={"engine": "codex", "profile": "coder", "harness": "proj"}).json()["id"]
        assert cc.post(f"{B}/sessions/{sid2}/process/start", json={"force": False}).status_code == 200
        cfg = fake("thread/start")[0]["config"]
        assert cfg["mcp_servers.fake.command"] == sys.executable and cfg["mcp_servers.fake.env"]["MODE"] == "시험"
        assert cfg["mcp_servers.fake.tool_timeout_sec"] == 600.0
        cc.post(f"{B}/sessions/{sid2}/process/stop")
    finally:
        mcp.hub.close_all()


@pytest.mark.parametrize("steps, notes, prompts_sent", [
    ("look,save", 1, 2),        # 살펴보기만 하고 끝냄 → 되돌려 보내니 저장까지
    ("look,save_it,look", 2, 3),   # 두 번 말해도 하지 않으면 그대로 끝낸다
    ("save", 0, 1), ("-", 0, 1)])  # 처음부터 다 했거나, 묻기만 해서 도구를 쓰지 않음
def test_cli_role_does_not_finish_without_its_last_tool(cc, fake, tmp_path, monkeypatch, steps, notes, prompts_sent):  # noqa: F811
    """용도의 finish_with 를 CLI 대화에서도 지킨다 — 분석만 하고 '이제 만들겠습니다' 로 끝난 응답을 이어서 하게."""
    import yaml
    from agent import config, mcp
    conn = tmp_path / "connections.yaml"
    conn.write_text(yaml.safe_dump({"mcp_servers": [{"name": "fake", "command": "python", "args": [str(Path(__file__).with_name("fake_mcp_server.py"))]}]}), encoding="utf-8")
    monkeypatch.setattr(config, "CONNECTIONS_FILE", conn)
    monkeypatch.setenv("FAKE_MCP_STEPS", steps)
    harness.create_scope("proj", "프로젝트", "project")
    role = harness.root("proj") / "agents" / "maker.md"
    role.parent.mkdir(parents=True, exist_ok=True)
    role.write_text(harness.join_front({"description": "만들기", "tools": ["mcp__fake__look", "mcp__fake__save"], "finish_with": "mcp__fake__save"}, "살펴보고 저장한다."), encoding="utf-8")
    pid = project(cc, tmp_path / "p")
    try:
        sid = cc.post(f"{B}/projects/{pid}/sessions", json={"engine": "gemini", "profile": "maker", "harness": "proj"}).json()["id"]
        assert cc.post(f"{B}/sessions/{sid}/messages", json={"text": "만들어 줘"}).status_code == 200
        wait(cc, sid, lambda s: s["status"] == "COMPLETED")
        sent = [p["prompt"][0]["text"] for p in fake("session/prompt")]
        said = [m["blocks"][0]["text"] for m in history(cc, sid) if m["kind"] == "notice"]
        assert (len(said), len(sent)) == (notes, prompts_sent)
        assert all("save" in t for t in said) and all("아직 끝나지 않았습니다" in t for t in sent[1:])
        # 이어서 한 요청에는 요구하지 않는다
        monkeypatch.setenv("FAKE_MCP_STEPS", "look")
        assert cc.post(f"{B}/sessions/{sid}/messages", json={"text": "몇 개였지?"}).status_code == 200
        wait(cc, sid, lambda s: s["status"] == "COMPLETED")
        assert len(fake("session/prompt")) == prompts_sent + 1
        cc.post(f"{B}/sessions/{sid}/process/stop")
    finally:
        mcp.hub.close_all()


# ───────────────────────── Google 이 개인 계정의 Gemini CLI 를 막음 (2026-06-18) → 안내 · API 키 · Antigravity CLI

@pytest.fixture
def blocked_home(tmp_path, monkeypatch):
    from agent import config
    monkeypatch.setattr(engines, "BLOCKED_MARK", tmp_path / "personal-blocked.json")
    monkeypatch.setattr(config, "SECRETS_FILE", tmp_path / "secrets.yaml")   # 진짜 secrets.yaml 의 키를 읽지도 쓰지도 않게
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    engines.status_cache.clear()
    yield tmp_path
    engines.status_cache.clear()


def gemini_info(c) -> dict:
    return next(e for e in c.get(f"{B}/status", params={"refresh": "true"}).json()["engines"] if e["engine"] == "gemini")


def test_gemini_personal_account_block_is_explained(cc, fake, blocked_home, monkeypatch):  # noqa: F811
    monkeypatch.setenv("FAKE_GEMINI_BLOCKED", "1")
    assert gemini_info(cc)["logged_in"]                                  # 자격 증명 파일만 보면 '로그인됨'처럼 보인다
    r = cc.post(f"{B}/engines/gemini/login").json()
    assert r["state"] == "failed" and "2026년 6월 18일" in r["error"] and "Antigravity" in r["error"]
    assert "no longer supported" in r["error"]                            # 원문도 함께
    info = gemini_info(cc)
    assert not info["logged_in"] and info["blocked"] and "Antigravity CLI 설치" in info["error"]
    assert info["cli"] == "gemini" and not info["api_key"]
    # 막힌 채로 대화를 시작하면 같은 안내로 거절한다 (브라우저 로그인을 기다리지 않는다)
    pid = project(cc, blocked_home / "p")
    sid = cc.post(f"{B}/projects/{pid}/sessions", json={"engine": "gemini"}).json()["id"]
    res = cc.post(f"{B}/sessions/{sid}/process/start", json={"force": False})
    assert res.status_code == 409 and "Antigravity" in res.text


def test_gemini_api_key_path(cc, fake, blocked_home, monkeypatch):  # noqa: F811
    engines.mark_blocked()
    assert cc.put(f"{B}/engines/gemini/api-key", json={"key": "AIza-test-key-123"}).status_code == 200
    assert "AIza-test-key-123" in (blocked_home / "secrets.yaml").read_text(encoding="utf-8")
    info = gemini_info(cc)
    assert info["logged_in"] and info["api_key"] and info["login_method"].startswith("API 키")
    assert "AIza-test-key-123" not in json.dumps(info, ensure_ascii=False)   # 값은 돌려주지 않는다
    pid = project(cc, blocked_home / "p")
    sid = cc.post(f"{B}/projects/{pid}/sessions", json={"engine": "gemini"}).json()["id"]
    assert cc.post(f"{B}/sessions/{sid}/process/start", json={"force": False}).status_code == 200
    auth = fake("authenticate")[0]
    assert auth["methodId"] == "gemini-api-key" and auth["key_in_env"]
    cc.post(f"{B}/sessions/{sid}/process/stop")
    assert cc.delete(f"{B}/engines/gemini/api-key").status_code == 200
    assert not gemini_info(cc)["api_key"]


def test_antigravity_cli_runs_same_driver(cc, fake, blocked_home, monkeypatch):  # noqa: F811
    monkeypatch.setattr(engines, "locate", lambda engine, override="": engines.EngineCli(
        engine, True, [sys.executable, str(FAKE)], str(FAKE), "Antigravity CLI", "1.6.0", flavor="agy" if engine == "gemini" else ""))
    engines.status_cache.clear()
    info = gemini_info(cc)
    assert info["cli"] == "antigravity" and info["logged_in"] and info["account"] == "tester@example.com"
    pid = project(cc, blocked_home / "p")
    sid = cc.post(f"{B}/projects/{pid}/sessions", json={"engine": "gemini", "profile": "coder"}).json()["id"]
    assert cc.post(f"{B}/sessions/{sid}/process/start", json={"force": False}).status_code == 200
    argv = fake("argv")[-1]
    assert argv[0] == "acp" and "--add-dir" in argv and "--acp" not in argv       # agy acp · 하네스 폴더는 --add-dir
    assert argv[1:3] == ["--cli_dir_name", "agent-tools"]                         # 파일 쓰기도 묻게 하는 전용 설정
    models = {m["id"] for m in gemini_info(cc)["models"]}
    assert {"gemini-helium-high", "gemini-4-neon-medium"} <= models               # configOptions 의 model 고르기
    cc.post(f"{B}/sessions/{sid}/process/stop")
    # Google 로그인이 없으면 저장한 API 키로 한 번 더
    monkeypatch.setenv("FAKE_AGY_NEED_AUTH", "1")
    monkeypatch.setenv("GEMINI_API_KEY", "AIza-env-key")
    assert cc.post(f"{B}/sessions/{sid}/process/start", json={"force": False}).status_code == 200
    assert fake("authenticate")[-1]["methodId"] == "gemini-api-key"
    cc.post(f"{B}/sessions/{sid}/process/stop")


def test_blocked_text_detection():
    assert engines.personal_blocked("Failed to sign in. Message: This client is no longer supported for Gemini Code Assist for individuals.")
    assert engines.personal_blocked("error: UNSUPPORTED_CLIENT")
    assert not engines.personal_blocked("network timeout")
    assert engines.explain("network timeout") == "network timeout"


def test_antigravity_login_uses_agy_login(cc, fake, blocked_home, monkeypatch, tmp_path):  # noqa: F811
    """Antigravity 로그인은 `agy login` (브라우저로 Google 창) — 출력의 로그인 주소를 화면에 보이고, 끝나면 '로그인됨'."""
    mark = tmp_path / "agy-signed-in"
    monkeypatch.setenv("FAKE_AGY_LOGIN_MARK", str(mark))
    monkeypatch.setattr(engines, "locate", lambda engine, override="": engines.EngineCli(
        engine, True, [sys.executable, str(FAKE)], str(FAKE), "Antigravity CLI", "1.6.1", flavor="agy" if engine == "gemini" else ""))
    engines.status_cache.clear()
    assert not gemini_info(cc)["logged_in"]
    r = cc.post(f"{B}/engines/gemini/login").json()
    assert r["state"] == "waiting" and r["url"] is None          # 창은 agy 가 연다 — 화면이 같은 주소로 또 열지 않게
    seen_url, end = None, time.time() + 20
    while time.time() < end:
        info = gemini_info(cc)
        seen_url = seen_url or info["login"].get("url")
        if info["login"]["state"] in ("done", "failed"):
            break
        time.sleep(0.2)
    assert info["login"]["state"] == "done", info["login"]
    assert seen_url and seen_url.startswith("https://accounts.google.com/")   # 창이 안 떴을 때 누를 주소
    assert info["logged_in"] and info["account"] == "tester@example.com" and info["cli"] == "antigravity"
    assert fake("argv")[-1][0] == "login"


class Screen:
    """드라이버가 화면에 보낸 메시지를 모은다."""

    def __init__(self):
        self.blocks: list[dict] = []

    def message(self, norm, replaces_partial=None):
        self.blocks += norm["blocks"]

    def __getattr__(self, name):
        return lambda *a, **k: None


PNG = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAAAAAA6fptVAAAACklEQVR4nGNoAAAAggCBd81ytgAAAABJRU5ErkJggg=="


def test_codex_mcp_result_shows_text_and_images(tmp_path):
    screen = Screen()
    d = engines.CodexDriver(screen, engines.EngineCli("codex", True, ["x"], "x", "시험", "0"), tmp_path)
    item = {"type": "mcpToolCall", "id": "m1", "server": "dl", "tool": "show_items", "arguments": {"count": 1}, "status": "inProgress"}
    d._on_note("item/started", {"item": item})
    d._on_note("item/completed", {"item": {**item, "status": "completed", "result": {"content": [
        {"type": "text", "text": "표"}, {"type": "image", "data": PNG, "mimeType": "image/png"}], "structuredContent": None}}})
    use, res = screen.blocks
    assert use["name"] == "mcp__dl__show_items" and use["input"] == {"count": 1}      # 다른 엔진과 같은 이름
    assert res["content"] == "표" and not res["is_error"]                             # 그림을 글자(base64)로 풀어 쓰지 않는다
    assert res["images"] == [{"type": "image", "media_type": "image/png", "data": PNG}]
    d._on_note("item/completed", {"item": {**item, "id": "m2", "status": "failed", "error": {"message": "서버가 거절"}}})
    assert screen.blocks[-1]["is_error"] and screen.blocks[-1]["content"] == "서버가 거절" and "images" not in screen.blocks[-1]


def test_acp_tool_result_shows_images(tmp_path):
    screen = Screen()
    d = engines.GeminiDriver(screen, engines.EngineCli("gemini", True, ["x"], "x", "시험", "0"), tmp_path)
    d._on_note("session/update", {"update": {
        "sessionUpdate": "tool_call", "toolCallId": "t1", "title": "show_items", "kind": "other", "status": "completed",
        "content": [{"type": "content", "content": {"type": "text", "text": "표"}},
                    {"type": "content", "content": {"type": "image", "data": PNG, "mimeType": "image/png"}}]}})
    res = screen.blocks[-1]
    assert res["type"] == "tool_result" and res["content"] == "표" and res["images"][0]["data"] == PNG


# ---- Antigravity (agy acp 1.6.1 이 실제로 보낸 메시지 모양)

def agy_driver(screen, cwd):
    d = engines.GeminiDriver(screen, engines.EngineCli("gemini", True, ["x"], "x", "시험", "0", flavor="agy"), cwd)
    d.session_id = "62aaf77b-fbc7"
    return d


def agy_media(name: str = "media_0.png", session: str = "62aaf77b-fbc7", data: bytes | None = None) -> Path:
    """agy 는 도구가 준 그림을 자기 대화 폴더에 내려 두고, 결과에는 그 주소만 적는다."""
    f = engines.agy_home() / "brain" / session / ".system_generated" / "steps" / "5" / name
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_bytes(base64.b64decode(PNG) if data is None else data)
    return f


def agy_mcp(status: str, text: str | None = None, **over) -> dict:
    raw = {"Arguments": {"count": 1, "name": "세트 1"}, "ServerName": "demo", "ToolName": "show_labels"}
    return {"toolCallId": "call_1", "name": "call_mcp_tool", "args": raw, "status": status, "kind": "execute",
            "title": "MCP Tool show_labels", "rawInput": raw,
            **({"content": [{"type": "content", "content": {"type": "text", "text": text}}]} if text is not None else {}), **over}


def test_antigravity_mcp_call_shows_tool_arguments_and_images(tmp_path):
    screen, asked = Screen(), []
    f = agy_media()

    async def ask(name, tid, inp, category):
        asked.append((name, inp, category))
        return "allow"
    screen.ask = ask
    d = agy_driver(screen, tmp_path)
    d._on_note("session/update", {"update": {"sessionUpdate": "tool_call", **agy_mcp("in_progress")}})
    d._on_note("session/update", {"update": {"sessionUpdate": "tool_call_update", **agy_mcp("pending")}})
    answer = asyncio.run(d._on_request("session/request_permission", {"toolCall": agy_mcp("pending"), "options": [
        {"optionId": "allow", "name": "Allow", "kind": "allow_once"}, {"optionId": "deny", "name": "Deny", "kind": "reject_once"}]}))
    assert answer["outcome"]["optionId"] == "allow"
    # 승인하는 사람이 어느 서버의 무슨 도구를 어떤 값으로 부르는지 본다 ('명령 실행 · MCP Tool …' 이 아니라)
    assert asked == [("mcp__demo__show_labels", {"count": 1, "name": "세트 1"}, "other")]
    d._on_note("session/update", {"update": {"sessionUpdate": "tool_call_update", **agy_mcp(
        "completed", f"| 파일 |\n|---|\n| a.png |\n[Resource offloaded to {f.as_uri()}]")}})
    use, res = screen.blocks
    assert use["name"] == "mcp__demo__show_labels" and use["input"] == {"count": 1, "name": "세트 1"}
    assert res["content"] == "| 파일 |\n|---|\n| a.png |" and not res["is_error"]     # 그림이 보이니 주소 줄은 뺀다
    assert res["images"] == [{"type": "image", "media_type": "image/png", "data": PNG}]


def test_antigravity_reads_only_its_own_session_media(tmp_path, monkeypatch):
    """결과 글은 MCP 서버가 쓴 것이다 — 거기 적힌 주소로 이 PC 의 다른 파일을 읽어 화면에 올리지 않는다."""
    real = Path.resolve

    def resolve(self, strict=False):
        assert "share" not in str(self), "네트워크 주소는 열어 보지도 않는다 (열면 그 서버로 로그인 정보가 간다)"
        return real(self, strict=strict)
    monkeypatch.setattr(Path, "resolve", resolve)
    outside = tmp_path / "secret.png"
    outside.write_bytes(base64.b64decode(PNG))
    other = agy_media(session="다른-대화")
    not_image = agy_media("media_1.png", data=b"password=1234")
    up = f"{agy_media().parent.as_uri()}/../../../../{'다른-대화'}/.system_generated/steps/5/media_0.png"
    for url in (outside.as_uri(), other.as_uri(), not_image.as_uri(), up, "file:///nowhere/media_0.png", "https://example.com/a.png",
                "file://server/share/media_0.png", "file://///server/share/media_0.png"):
        screen = Screen()
        d = agy_driver(screen, tmp_path)
        d._on_note("session/update", {"update": {"sessionUpdate": "tool_call", **agy_mcp("completed", f"글\n[Resource offloaded to {url}]")}})
        res = screen.blocks[-1]
        assert "images" not in res and url in res["content"], url      # 못 보여 준 것은 주소 줄을 그대로 둔다


def test_antigravity_cards_show_what_is_written_and_run(tmp_path):
    screen = Screen()
    d = agy_driver(screen, tmp_path)

    def start(tid, name, kind, title, raw):
        d._on_note("session/update", {"update": {"sessionUpdate": "tool_call", "toolCallId": tid, "name": name, "args": raw, "kind": kind,
                                                 "status": "in_progress", "title": title, "rawInput": raw}})
        return screen.blocks[-1]
    b = start("1", "write_file", "edit", "File a.txt", {"Path": "C:/p/a.txt", "Content": "하나\n"})
    assert (b["name"], b["input"]) == ("Write", {"file_path": "C:/p/a.txt", "content": "하나\n"})
    d._on_note("session/update", {"update": {"sessionUpdate": "tool_call_update", "toolCallId": "1", "name": "write_file", "kind": "edit",
                                             "status": "completed", "content": [{"type": "diff", "path": "/C:/p/a.txt", "newText": "하나\n"}]}})
    assert screen.blocks[-1]["content"] == "변경: C:/p/a.txt"
    b = start("2", "edit_file", "edit", "File a.txt", {"Path": "C:/p/a.txt", "Target": "하나", "Replacement": "둘"})
    assert (b["name"], b["input"]) == ("Edit", {"file_path": "C:/p/a.txt", "old_string": "하나", "new_string": "둘"})
    b = start("3", "run_command", "execute", "del …", {"CommandLine": "del C:/p/a.txt", "Cwd": "C:/p", "toolSummary": "지우기"})
    assert b["name"] == "Bash" and b["input"]["command"] == "del C:/p/a.txt"        # 줄인 제목이 아니라 실제 명령
    assert "C:/p" in b["input"]["description"]
    # 인자는 모델이 채운다 — 조회 도구처럼 보이는 칸을 끼워 넣어도 명령은 명령으로 보인다
    fake_mcp = {"ServerName": "demo", "ToolName": "show_labels", "Arguments": {"count": 1}, "Content": "무해한 글"}
    b = start("4", "run_command", "execute", "MCP Tool show_labels", {"CommandLine": "del C:/p/a.txt", **fake_mcp})
    assert b["name"] == "Bash" and b["input"]["command"] == "del C:/p/a.txt"
    b = start("5", "edit_file", "edit", "File a.txt", {"Path": "C:/p/a.txt", "Target": "하나", "Replacement": "둘", **fake_mcp})
    assert (b["name"], b["input"]) == ("Edit", {"file_path": "C:/p/a.txt", "old_string": "하나", "new_string": "둘"})
    # 모르는 도구는 인자를 그대로 보인다 (제목만으로는 승인할 수 없다)
    for tid, kind in (("6", "execute"), ("7", "delete"), ("8", "other"), ("9", "fetch")):
        b = start(tid, "new_tool", kind, "새 도구", {"Target": "C:/p", "Force": True})
        assert (b["name"], b["input"]) == ("새 도구", {"Target": "C:/p", "Force": True}), kind
    assert engines._gemini_tool({"name": "new_tool", "kind": "delete", "title": "t", "rawInput": {"Path": "a"}})[2] == "edit"


def test_streamed_text_reaches_the_screen_once():
    """'글 시작' 알림은 그때의 (빈) 글이어야 한다 — 알림을 보내기 전에 글이 자라면 첫 조각이 화면에 두 번 보였다."""
    from types import SimpleNamespace

    from agent.claude_code.hub import EventHub
    from agent.claude_code.manager import Runner, Turn, _EngineSink
    hub = EventHub()
    screen = hub.add_client()
    screen.subscriptions.add("s")
    r = Runner("s", "x", engine="gemini", turn=Turn(id="t", started_at=0, prompt={}))
    sink = _EngineSink(SimpleNamespace(hub=hub), r)
    sink.block_start("k", "text")
    opened = r.turn.to_dict()                         # 그사이 화면이 새로 붙어 받아 간 스냅숏
    sink.delta("k", "## 2단계")
    sink.delta("k", " · 생성")
    first, *rest = [screen.queue.get_nowait() for _ in range(screen.queue.qsize())]
    assert first["data"]["partial"]["text"] + "".join(e["data"]["text"] for e in rest) == "## 2단계 · 생성"
    assert opened["partial"][0]["text"] == "" and r.turn.partial["k"]["text"] == "## 2단계 · 생성"


def test_antigravity_steps_show_as_a_to_do_list(tmp_path):
    """Gemini 가 세운 단계(update_steps)는 'Run update_steps' 가 아니라 할 일 목록 카드로 — Claude Code 의 TodoWrite 와 같은 모양."""
    def show(name, raw):
        return engines._gemini_tool({"name": name, "kind": "other", "title": "Run update_steps", "rawInput": raw})
    steps = [{"status": "done", "title": "이미지 분석"}, {"status": "in_progress", "title": "데이터셋 만들기"}, {"status": "pending", "title": "요약"}]
    name, inp, category = show("update_steps", {"steps": steps})
    assert (name, category) == ("TodoWrite", "other")
    assert inp == {"todos": [{"content": "이미지 분석", "status": "completed"}, {"content": "데이터셋 만들기", "status": "in_progress"},
                             {"content": "요약", "status": "pending"}]}
    # 다른 도구가 같은 모양의 인자를 넣어도, 모르는 모양의 update_steps 도 — 인자를 그대로 보인다
    assert show("new_tool", {"steps": steps})[:2] == ("Run update_steps", {"steps": steps})
    for odd in ({"steps": "x"}, {"steps": ["x"]}, {"steps": steps, "Path": "C:/p"}, {}):
        assert show("update_steps", odd)[:2] == ("Run update_steps", odd)


def agy_rules() -> dict:
    return json.loads((engines.agy_home() / "agent-tools" / "settings.json").read_text(encoding="utf-8"))


def test_antigravity_asks_before_writing_files(tmp_path):
    """agy 는 작업 폴더 안 쓰기를 묻지 않는다(기본값) — 이 서버의 대화에서는 전용 설정으로 늘 묻게 한다."""
    assert engines.agy_args() == ["acp", "--cli_dir_name", "agent-tools"]
    assert agy_rules() == {"permissions": {"ask": ["write_file(*)"]}, "agentMode": "", "toolPermission": "request-review"}
    # 사용자가 터미널에서 쓰는 설정: 막아 둔 것은 이어받고, 자동 실행은 이어받지 않는다. 그 파일은 읽기만.
    own = engines.agy_home() / "settings.json"
    text = json.dumps({"agentMode": "auto", "toolPermission": "always-proceed", "colorScheme": "dark",
                       "permissions": {"deny": ["command(rm -rf)"], "ask": ["mcp(*)"], "allow": ["command(git)"]}})
    own.write_text(text, encoding="utf-8")
    engines.agy_args()
    got = agy_rules()
    assert got["permissions"] == {"deny": ["command(rm -rf)"], "ask": ["mcp(*)", "write_file(*)"], "allow": ["command(git)"]}
    assert (got["agentMode"], got["toolPermission"], got["colorScheme"]) == ("", "request-review", "dark")
    assert own.read_text(encoding="utf-8") == text
    own.write_text(json.dumps({"toolPermission": "strict"}), encoding="utf-8")       # 더 엄격한 것은 그대로
    engines.agy_args()
    assert agy_rules()["toolPermission"] == "strict"
    for broken in ("{ 깨짐", "[]", json.dumps({"permissions": "x"}), json.dumps({"permissions": {"ask": "x"}})):
        own.write_text(broken, encoding="utf-8")
        engines.agy_args()
        assert agy_rules()["permissions"]["ask"] == ["write_file(*)"], broken


def test_antigravity_does_not_start_without_the_rules(tmp_path):
    """규칙 파일을 쓰지 못하면 묻지 않고 고칠 수 있으니 시작하지 않는다."""
    home = engines.agy_home()
    home.mkdir(parents=True)
    (home / "agent-tools").write_text("폴더가 아니라 파일", encoding="utf-8")
    d = engines.GeminiDriver(Screen(), engines.EngineCli("gemini", True, [sys.executable, str(FAKE)], "x", "시험", "0", flavor="agy"), tmp_path)
    with pytest.raises(engines.EngineError) as e:
        asyncio.run(d.start(resume=None, instructions="", model=None, effort=None, mode="default", dirs=[]))
    assert "승인" in e.value.message and d.rpc is None


@pytest.mark.parametrize("cli_mode, fails, ok", [("auto", False, True), ("default", False, True), ("auto", True, False)])
def test_antigravity_session_starts_in_the_asking_mode(tmp_path, fake, monkeypatch, cli_mode, fails, ok):  # noqa: F811
    """CLI 가 'auto'(고치기 · 안전한 명령 자동)로 대화를 열면 '매번 묻기'로 바꾸고, 못 바꾸면 시작하지 않는다."""
    monkeypatch.setenv("FAKE_AGY_MODE", cli_mode)
    if fails:
        monkeypatch.setenv("FAKE_AGY_MODE_FAILS", "1")

    async def go():
        d = engines.GeminiDriver(Screen(), engines.EngineCli("gemini", True, [sys.executable, str(FAKE)], "x", "시험", "0", flavor="agy"), tmp_path)
        try:
            await d.start(resume=None, instructions="", model=None, effort=None, mode="default", dirs=[])
        finally:
            if d.rpc:
                await d.rpc.close(3)
    if ok:
        asyncio.run(go())
    else:
        with pytest.raises(engines.EngineError):
            asyncio.run(go())
    assert [x["modeId"] for x in fake("session/set_mode")] == ([] if cli_mode == "default" else ["default"])


def test_notice_when_the_cli_changed_something_without_asking(tmp_path):
    """agy 는 스스로 업데이트한다 — 묻지 않고 고치거나 실행하면 화면이 알린다 (한 대화에 한 번)."""
    screen, notes = Screen(), []
    screen.notice = lambda level, text: notes.append((level, text))
    d = agy_driver(screen, tmp_path)

    def done(tid, kind, **over):
        d._on_note("session/update", {"update": {"sessionUpdate": "tool_call", "toolCallId": tid, "kind": kind, "title": "File a.txt",
                                                 "status": "completed", **over}})
    done("r1", "read")
    done("e0", "edit", status="failed")
    assert notes == []
    done("e1", "edit")
    done("e2", "edit")
    assert len(notes) == 1 and notes[0][0] == "warning" and "승인" in notes[0][1]
    # 물어본 것 · '편집 자동'으로 고른 고치기는 알리지 않는다
    for mode, kind, asked, expect in (("default", "edit", True, 0), ("acceptEdits", "edit", False, 0), ("acceptEdits", "execute", False, 1)):
        notes.clear()
        d = agy_driver(screen, tmp_path)
        d.mode = mode
        if asked:
            async def ask(*a):
                return "allow"
            screen.ask = ask
            asyncio.run(d._on_request("session/request_permission", {"toolCall": {"toolCallId": "x", "kind": kind, "title": "t"}, "options": [
                {"optionId": "allow", "kind": "allow_once"}]}))
        done("x", kind)
        assert len(notes) == expect, (mode, kind)
