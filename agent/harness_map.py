"""하네스 맵: 하네스 하나가 어떻게 이어져 있는지 노드 · 선으로 (설정 › 하네스 › 맵).

    하네스 → 명령('/') · 워크플로 → 용도 → 도구 → MCP 서버
         └→ 자료 폴더

파일을 읽기만 한다. MCP 서버는 이미 연결돼 있을 때만 도구 목록과 대조하고(없는 도구를 찾아낸다), probe=True 면 연결해 본다.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from agent import harness, mcp
from agent.config import Settings
from agent.profiles import list_profiles, load_profile
from agent.tools import REGISTRY
from agent.workflow import list_workflows, load_workflow


@dataclass
class Node:
    id: str
    kind: str                 # harness · command · workflow · role · tool · server · docs
    title: str
    description: str = ""
    path: str = ""            # 고칠 파일 (하네스 안 경로)
    scope: str = ""           # 그 파일이 든 하네스 ('' = 공통)
    access: str = ""          # 도구: read(바로 실행) · approve(승인) · '' (모름)
    problem: str = ""         # 끊긴 곳 · 잘못된 곳 (비면 정상)
    note: str = ""            # 문제는 아닌 안내
    items: list[dict[str, str]] = field(default_factory=list)   # 자료 폴더의 파일 [{title, path}]


@dataclass
class Map:
    scope: str
    title: str
    nodes: dict[str, Node] = field(default_factory=dict)
    edges: list[tuple[str, str]] = field(default_factory=list)

    def add(self, node: Node) -> str:
        self.nodes.setdefault(node.id, node)
        return node.id

    def link(self, a: str, b: str) -> None:
        if (a, b) not in self.edges:
            self.edges.append((a, b))


def _server(m: Map, settings: Settings, name: str, probe: bool, cache: dict[str, dict[str, Any] | None]) -> str:
    """MCP 서버 노드. cache[name] = {도구: {description, read}} 또는 None (연결 전이라 모름)."""
    sid = f"server:{name}"
    if sid in m.nodes:
        return sid
    server = next((s for s in settings.mcp_servers if s.name == name), None)
    node = Node(sid, "server", (server.title if server else "") or name, server.description if server else "")
    cache[name] = None
    if server is None:
        node.problem = f"MCP 서버 '{name}' 가 등록돼 있지 않습니다 (상태 · 연결 › MCP 서버)"
    elif not server.enabled:
        node.problem = "꺼져 있는 MCP 서버입니다 (상태 · 연결 › MCP 서버에서 켠다)"
    else:
        tools = mcp.hub.known(server)
        if tools is None and probe:
            r = mcp.probe(settings, name)
            if r["ok"]:
                tools = r["tools"]
            else:
                node.problem = f"연결하지 못했습니다: {r['error']}"
        if tools is not None:
            cache[name] = {t["name"]: t for t in tools}
            node.note = f"연결됨 · 도구 {len(tools)}개"
        elif not node.problem:
            node.note = "아직 연결하지 않아 도구 설명 · 읽기/승인 구분을 모릅니다"
    return m.add(node)


def _tool(m: Map, settings: Settings, role: str, ref: str, probe: bool, cache: dict[str, dict[str, Any] | None]) -> None:
    if not mcp.is_ref(ref):
        t = REGISTRY[ref]
        m.link(role, m.add(Node(f"tool:{ref}", "tool", ref, t.description, access="read" if t.permission == "read" else "approve")))
        return
    name, one = mcp.split_ref(ref)
    sid = _server(m, settings, name, probe, cache)
    known = cache.get(name)
    if not one and known is None:      # 서버의 도구 전부인데 목록을 모른다 → 서버로 바로 잇는다
        m.link(role, sid)
        return
    for x in [one] if one else sorted(known or {}):
        node = Node(f"tool:{mcp.tool_name(name, x)}", "tool", x)
        # 용도에는 모델에게 보이는 이름(안전한 글자로 바꾼 것)으로 적을 수도 있다 — attach 와 같은 규칙
        info = next((t for n, t in (known or {}).items() if mcp.tool_name(name, n) == mcp.tool_name(name, x)), None)
        if info:
            node.description, node.access = info["description"], "read" if info["read"] else "approve"
        elif known is not None:
            node.problem = f"MCP 서버 '{name}' 에 이 도구가 없습니다"
        m.link(role, m.add(node))
        m.link(node.id, sid)


def _role(m: Map, settings: Settings, name: str, probe: bool, cache: dict[str, dict[str, Any] | None]) -> str:
    """용도 노드 (이 하네스 → 공통 하네스 → config/agents 순서로 찾는다) 와 그 도구들."""
    rid = f"role:{name}"
    if rid in m.nodes:
        return rid
    scopes = ["", m.scope] if m.scope else [""]
    found = harness.find_role(name, scopes)
    if found is None and name not in list_profiles():
        return m.add(Node(rid, "role", name, problem=f"'{name}' 용도가 없습니다"))
    node = Node(rid, "role", name)
    tools: list[str] = []
    unknown: list[str] = []
    try:
        profile = load_profile(name, scopes=scopes)
        node.description, tools = profile.description, list(profile.tools)
    except Exception as e:  # noqa: BLE001 — 잘못된 파일도 맵에는 보여 준다
        node.problem = f"용도를 읽을 수 없습니다: {e}"
    if found:
        node.scope, node.path = found[0], f"{harness.ROLES}/{name}.md"
        unknown = harness.tools_from(harness.split_front(found[1])[0].get("tools"))[1]
        if found[0] != m.scope:
            node.note = "공통 하네스의 용도"
    else:
        node.note = "설정 › 용도 (config/agents) 의 용도"
    if unknown and not node.problem:
        node.problem = f"모르는 도구 이름: {', '.join(unknown)}"
    m.add(node)
    for ref in tools:
        if mcp.is_ref(ref) or ref in REGISTRY:
            _tool(m, settings, rid, ref, probe, cache)
    return rid


def build(settings: Settings, scope: str = "", probe: bool = False) -> Map:
    sc = harness.get_scope(scope) if scope else None
    m = Map(scope=scope, title=sc.title if sc else "공통")
    cache: dict[str, dict[str, Any] | None] = {}
    _, docs = harness.scan(scope)
    top = next((d for d in docs if d.path == harness.AGENT_MD), None)
    hub = m.add(Node("harness", "harness", m.title, sc.description if sc else "모든 실행에 붙는 공통 하네스",
                     path=top.path if top else "", scope=scope, problem=top.error if top else "",
                     note="" if top else "지침(AGENT.md)이 아직 없습니다"))
    roles = harness.role_names(scope)
    for d in docs:
        if d.kind != "command":
            continue
        name = d.path.rsplit("/", 1)[-1][:-3]
        text = (harness.root(scope) / d.path).read_text(encoding="utf-8", errors="replace")
        role = harness.command_role(harness.split_front(text)[0])
        cid = m.add(Node(f"command:{name}", "command", f"/{name}", d.description, path=d.path, scope=scope, problem=d.error,
                         note="" if role else "용도를 정하지 않음 — 입력창에서 고른 용도로 실행 (머리말 role: 로 정한다)"))
        m.link(hub, cid)
        if role:
            m.link(cid, _role(m, settings, role, probe, cache))
    for w in list_workflows():
        try:
            wf = load_workflow(w)
        except Exception:  # noqa: BLE001 — 깨진 워크플로는 설정 화면이 따로 알린다
            continue
        mine = [n for n in wf.nodes if n.harness == scope]
        if not mine:
            continue
        wid = m.add(Node(f"workflow:{w}", "workflow", w, wf.description))
        m.link(hub, wid)
        for n in mine:
            m.link(wid, _role(m, settings, n.profile, probe, cache))
    for name in roles:
        rid = _role(m, settings, name, probe, cache)
        if not any(b == rid for _, b in m.edges):   # 부르는 명령 · 워크플로가 없는 용도는 하네스에서 바로
            m.link(hub, rid)
    for name in harness.mcp_names([scope]):         # 하네스 머리말 mcp: — 모든 용도에 붙는 서버
        m.link(hub, _server(m, settings, name, probe, cache))
    folders: dict[str, list[harness.Doc]] = {}
    for d in docs:
        if d.kind == "doc":
            folders.setdefault(d.folder, []).append(d)
    for path, items in sorted(folders.items()):
        bad = [d.title for d in items if d.error]
        m.link(hub, m.add(Node(f"docs:{path}", "docs", path or "(맨 위)", f"자료 {len(items)}개", scope=scope,
                               problem=f"머리말 오류: {', '.join(bad)}" if bad else "",
                               items=[{"title": d.title, "path": d.path} for d in items])))
    return m
