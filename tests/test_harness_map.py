"""하네스 맵 (agent/harness_map.py · GET /api/v1/harness/map): 노드 · 선 · 끊긴 곳."""
from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import server.app as srv
from agent import harness, harness_map, mcp
from agent.config import McpServer
from server import deps

FAKE = str(Path(__file__).with_name("fake_mcp_server.py"))


@pytest.fixture
def proj(settings, monkeypatch):
    harness.create_scope("proj-x", "프로젝트 X", "project")
    harness.write("agents/maker.md", "---\nname: maker\ndescription: 만들기\ntools: [read_file, write_file, "
                  "mcp__fake__count_items, mcp__fake__make_item, mcp__fake__gone]\n---\n만든다\n", "proj-x")
    harness.write("agents/idle.md", "---\nname: idle\ntools: [read_file]\n---\n아무 명령도 안 부른다\n", "proj-x")
    harness.write("commands/make.md", "---\ndescription: 만들기\nrole: maker\n---\n만들어 줘\n", "proj-x")
    harness.write("commands/free.md", "아무 용도로나\n", "proj-x")
    harness.write("commands/lost.md", "---\nrole: nobody\n---\n없는 용도\n", "proj-x")
    harness.write("자료/a.md", "# 가\n글\n", "proj-x")
    settings.mcp_servers = [McpServer(name="fake", title="가짜", command="python", args=[FAKE])]
    monkeypatch.setattr(deps, "load_settings", lambda: settings)
    yield settings
    mcp.hub.close_all()


def test_map_links_commands_roles_tools_and_servers(proj):
    m = harness_map.build(proj, "proj-x")
    e = set(m.edges)
    assert {("harness", "command:make"), ("command:make", "role:maker"), ("role:maker", "tool:read_file"),
            ("role:maker", "tool:mcp__fake__count_items"), ("tool:mcp__fake__count_items", "server:fake"),
            ("harness", "role:idle"), ("harness", "docs:자료")} <= e
    assert ("harness", "role:maker") not in e                                  # 명령이 부르는 용도는 명령에서만 잇는다
    assert m.nodes["role:maker"].path == "agents/maker.md" and m.nodes["role:maker"].scope == "proj-x"
    assert m.nodes["tool:read_file"].access == "read" and m.nodes["tool:write_file"].access == "approve"
    assert "용도를 정하지 않음" in m.nodes["command:free"].note
    assert "없습니다" in m.nodes["role:nobody"].problem
    assert m.nodes["docs:자료"].items == [{"title": "가", "path": "자료/a.md"}]
    # 연결 전: 도구를 모른다 (문제로 치지 않는다) · 서버를 띄우지 않는다
    assert m.nodes["tool:mcp__fake__gone"].problem == "" and not mcp.hub.status()


def test_probe_finds_missing_tools_and_permissions(proj):
    m = harness_map.build(proj, "proj-x", probe=True)
    assert m.nodes["tool:mcp__fake__count_items"].access == "read" and m.nodes["tool:mcp__fake__make_item"].access == "approve"
    assert "이 도구가 없습니다" in m.nodes["tool:mcp__fake__gone"].problem
    again = harness_map.build(proj, "proj-x")                                  # 이미 연결됐으면 probe 없이도 안다
    assert again.nodes["tool:mcp__fake__make_item"].access == "approve"


def test_whole_server_and_broken_servers(proj):
    (harness.root("proj-x") / "agents/idle.md").write_text(     # 손으로 고친 파일 (화면 저장은 모르는 도구를 막는다)
        "---\nname: idle\ntools: [mcp__fake, mcp__nope, Bogus]\n---\nx\n", encoding="utf-8")
    m = harness_map.build(proj, "proj-x")
    assert ("role:idle", "server:fake") in m.edges and "등록돼 있지 않습니다" in m.nodes["server:nope"].problem
    assert "Bogus" in m.nodes["role:idle"].problem
    m = harness_map.build(proj, "proj-x", probe=True)
    assert ("role:idle", "tool:mcp__fake__echo_env") in m.edges and ("role:idle", "server:fake") not in m.edges
    proj.mcp_servers[0].enabled = False
    assert "꺼져" in harness_map.build(proj, "proj-x").nodes["server:fake"].problem


def test_map_api(proj):
    c = TestClient(srv.app, base_url="http://127.0.0.1")
    r = c.get("/api/v1/harness/map", params={"scope": "proj-x"}).json()
    ids = {n["id"] for n in r["nodes"]}
    assert r["title"] == "프로젝트 X" and all(x["source"] in ids and x["target"] in ids for x in r["edges"])
    assert c.get("/api/v1/harness/map").json()["title"] == "공통"
    assert c.get("/api/v1/harness/map", params={"scope": "nope"}).status_code == 404
