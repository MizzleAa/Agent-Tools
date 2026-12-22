"""MCP 서버 관리 API (/api/v1/mcp-servers) · 상태 · 설정 묶음. 실제 config 폴더는 건드리지 않는다."""
from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import server.app as srv
from agent import config, connections, harness, mcp
from agent.config import ApiEndpoint, load_settings
from server import deps
from tests.test_multiuser import H

FAKE = str(Path(__file__).with_name("fake_mcp_server.py"))


@pytest.fixture
def c(tmp_path, monkeypatch, settings):
    from agent import profiles
    monkeypatch.setattr(config, "CONNECTIONS_FILE", tmp_path / "connections.yaml")
    monkeypatch.setattr(config, "SECRETS_FILE", tmp_path / "secrets.yaml")
    monkeypatch.setattr(config, "CONFIG_DIR", tmp_path)
    monkeypatch.setattr(profiles, "AGENTS_DIR", tmp_path / "agents")   # 용도 저장 시험이 진짜 config/agents 에 쓰지 않게
    (tmp_path / "agents").mkdir()
    settings.apis = [ApiEndpoint(name="datasetapi", base_url="http://10.1.2.3:20000")]

    def fresh():   # 서버는 요청마다 설정 파일을 다시 읽는다 — 테스트 설정 + connections.yaml 의 MCP 서버
        s = settings.model_copy(deep=True)
        s.mcp_servers = load_settings(tmp_path / "없음.yaml").mcp_servers
        return s

    monkeypatch.setattr(deps, "load_settings", fresh)
    monkeypatch.setattr(deps, "view_settings", lambda who=None: fresh())
    yield TestClient(srv.app, base_url="http://127.0.0.1")
    mcp.hub.close_all()


BODY = {"name": "fake", "title": "가짜 서버", "command": "python", "args": [FAKE], "api": "datasetapi",
        "env": {"MODE": "시험"}}


def test_register_test_update_delete(c):
    assert c.post("/api/v1/mcp-servers", json=BODY, headers=H).status_code == 201
    assert c.post("/api/v1/mcp-servers", json=BODY, headers=H).status_code == 400        # 같은 이름
    info = {m["name"]: m for m in c.get("/api/v1/status").json()["intranet"]["mcp_servers"]}["fake"]
    assert info["title"] == "가짜 서버" and info["api"] == "datasetapi" and info["managed"] and not info["connected"]
    assert info["env"] == {"MODE": "시험"}

    probe = c.post("/api/v1/mcp-servers/fake/test", headers=H).json()
    assert probe["ok"] and probe["server"].startswith("fake") and "가짜 서버 안내" in probe["instructions"]
    tools = {t["name"]: t for t in probe["tools"]}
    assert tools["count_items"]["read"] and not tools["make_item"]["read"]
    info = {m["name"]: m for m in c.get("/api/v1/status").json()["intranet"]["mcp_servers"]}["fake"]
    assert info["connected"] and info["tools"] == len(tools)

    up = c.put("/api/v1/mcp-servers/fake", json={**BODY, "title": "새 이름", "timeout": 30, "read_tools": ["make_item"]},
               headers=H)
    assert up.status_code == 200
    m = load_settings(Path(config.CONNECTIONS_FILE).parent / "없음.yaml").mcp_servers[0]
    assert (m.title, m.timeout, m.read_tools) == ("새 이름", 30, ["make_item"])
    assert not [x for x in mcp.hub.status() if x["name"] == "fake"]                         # 고치면 떠 있던 연결은 닫는다
    probe = c.post("/api/v1/mcp-servers/fake/test", headers=H).json()
    assert {t["name"]: t for t in probe["tools"]}["make_item"]["read"]

    assert c.delete("/api/v1/mcp-servers/fake", headers=H).status_code == 200
    assert c.get("/api/v1/status").json()["intranet"]["mcp_servers"] == []
    assert c.delete("/api/v1/mcp-servers/fake", headers=H).status_code == 400
    assert c.post("/api/v1/mcp-servers/fake/test", headers=H).status_code == 404


@pytest.mark.parametrize("bad, why", [
    ({"name": "Bad__Name"}, "이름"),
    ({"name": "x__y"}, "이름"),
    ({"transport": "http", "url": "ftp://x"}, "http"),
    ({"command": ""}, "프로그램"),
    ({"api": "없는-api"}, "사내 API"),
    ({"env": {"bad key": "1"}}, "환경변수"),
    ({"timeout": 1}, "시간"),
])
def test_validation(c, bad, why):
    r = c.post("/api/v1/mcp-servers", json={**BODY, **bad}, headers=H)
    assert r.status_code == 400 and why in r.json()["detail"]


def test_failed_probe_explains(c):
    assert c.post("/api/v1/mcp-servers", json={**BODY, "name": "broken", "command": "no-such-program-xyz"},
                  headers=H).status_code == 201
    probe = c.post("/api/v1/mcp-servers/broken/test", headers=H).json()
    assert not probe["ok"] and "프로그램" in probe["error"]


def test_profiles_accept_mcp_and_bundle_lists_servers(c):
    c.post("/api/v1/mcp-servers", json=BODY, headers=H)
    harness.create_scope("proj", "프로젝트", "project")
    f = harness.root("proj") / "AGENT.md"
    meta, body = harness.split_front(f.read_text(encoding="utf-8"))
    f.write_text(harness.join_front({**meta, "mcp": ["fake"]}, body), encoding="utf-8")
    bundle = c.get("/api/v1/settings").json()
    assert [m["name"] for m in bundle["mcp_servers"]] == ["fake"]
    assert {h["id"]: h for h in bundle["harnesses"]}["proj"]["mcp"] == ["fake"]
    prof = {"name": "mcp-user", "system_prompt": "MCP 도구로 일한다", "tools": ["mcp__fake", "read_file"]}
    r = c.post("/api/v1/settings/profiles", json=prof, headers=H)
    assert r.status_code == 201, r.text
    assert c.post("/api/v1/settings/profiles", json={**prof, "name": "bad-tools", "tools": ["nope_tool"]},
                  headers=H).status_code == 400
    connections.remove_mcp_server("fake")
