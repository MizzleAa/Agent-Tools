// MCP 서버 카드: 에이전트가 도구를 빌려 쓰는 서버 (에이전트 = MCP 의 바깥쪽). 등록 · 고치기 · 연결 시험 · 켜고 끄기 · 지우기
import { useState } from 'react';
import { api, type Schemas } from '@/api';
import { Badge, Chip } from '@/ui/form';
import { useUi } from '@/ui/UiProvider';
import { useAction } from './parts';

type Info = Schemas['McpServerInfo'];
type Body = Schemas['McpServerBody'];
type Probe = Schemas['McpProbe'];

const lines = (text: string) => text.split('\n').map((x) => x.trim()).filter(Boolean);
/** 'KEY=값' 줄들 ↔ {KEY: 값} */
const toMap = (text: string) => Object.fromEntries(lines(text).filter((l) => l.includes('=')).map((l) => {
  const i = l.indexOf('=');
  return [l.slice(0, i).trim(), l.slice(i + 1).trim()];
}));
const fromMap = (m?: Record<string, string>) => Object.entries(m ?? {}).map(([k, v]) => `${k}=${v}`).join('\n');

function blank(): Body {
  return { name: '', title: '', description: '', transport: 'stdio', command: 'python', args: [], cwd: '', env: {}, url: '',
    headers: {}, api: '', enabled: true, timeout: 600, read_tools: [] };
}

function fromInfo(m: Info): Body {
  return { name: m.name, title: m.title ?? '', description: m.description ?? '', transport: m.transport, command: m.command ?? '',
    args: m.args ?? [], cwd: m.cwd ?? '', env: m.env ?? {}, url: m.url ?? '', headers: m.headers ?? {}, api: m.api ?? '',
    enabled: m.enabled, timeout: m.timeout, read_tools: m.read_tools ?? [] };
}

/** 등록 · 고치기 폼. 이름은 등록할 때만 정한다 (도구 이름 mcp__<이름>__<도구> 에 들어간다) */
function McpForm({ initial, apis, editing, onDone }: { initial: Body; apis: Schemas['ApiInfo'][]; editing: boolean; onDone: () => void }) {
  const act = useAction();
  const [b, setB] = useState<Body>(initial);
  const [args, setArgs] = useState((initial.args ?? []).join('\n'));
  const [env, setEnv] = useState(fromMap(initial.env));
  const [headers, setHeaders] = useState(fromMap(initial.headers));
  const [reads, setReads] = useState((initial.read_tools ?? []).join(', '));
  const set = <K extends keyof Body>(k: K, v: Body[K]) => setB((x) => ({ ...x, [k]: v }));
  const stdio = b.transport === 'stdio';
  const save = async () => {
    const body: Body = { ...b, args: lines(args), env: toMap(env), headers: toMap(headers),
      read_tools: reads.split(',').map((x) => x.trim()).filter(Boolean) };
    if (await act(() => (editing ? api.mcp.update(b.name!, body) : api.mcp.add(body)))) onDone();
  };
  return (
    <div className="mcp-form">
      <div className="form-row">
        <input type="text" size={12} placeholder="이름 (예: dldata)" value={b.name} disabled={editing} onChange={(e) => set('name', e.target.value)} />
        <input type="text" className="grow" placeholder="화면에 보일 이름 (선택)" value={b.title} onChange={(e) => set('title', e.target.value)} />
        <select value={b.transport} onChange={(e) => set('transport', e.target.value as Body['transport'])} aria-label="연결 방식">
          <option value="stdio">이 PC 에서 띄우기 (stdio)</option>
          <option value="http">주소로 붙기 (HTTP)</option>
        </select>
      </div>
      <div className="form-row">
        <input type="text" className="grow" placeholder="설명 (선택 — 모델에게도 보입니다)" value={b.description} onChange={(e) => set('description', e.target.value)} />
      </div>
      {stdio ? <>
        <div className="form-row">
          <input type="text" size={14} placeholder="프로그램 (python · node …)" value={b.command} onChange={(e) => set('command', e.target.value)} />
          <textarea className="grow" rows={2} placeholder={'인자 (한 줄에 하나)  예) C:\\workspace\\mcp\\서버\\server.py'} value={args} onChange={(e) => setArgs(e.target.value)} />
        </div>
        <div className="form-row">
          <input type="text" className="grow" placeholder="작업 폴더 (선택)" value={b.cwd} onChange={(e) => set('cwd', e.target.value)} />
          <select value={b.api} onChange={(e) => set('api', e.target.value)} aria-label="이어 둘 사내 API" title="고르면 그 API 의 주소·계정을 API_* 환경변수로 넘깁니다">
            <option value="">사내 API 이어 두기 (선택)</option>
            {apis.map((a) => <option key={a.name} value={a.name}>{a.name}{a.title ? ` — ${a.title}` : ''}</option>)}
          </select>
        </div>
        <div className="form-row">
          <textarea className="grow" rows={2} placeholder={'환경변수 (선택, 줄마다 이름=값)  비밀 값은 TOKEN=${secret:이름} — 값은 \'사내 API\' 인증 칸 · secrets 에'}
            value={env} onChange={(e) => setEnv(e.target.value)} />
        </div>
      </> : <>
        <div className="form-row">
          <input type="url" className="grow" placeholder="서버 주소  예) http://10.1.2.3:8000/mcp" value={b.url} onChange={(e) => set('url', e.target.value)} />
        </div>
        <div className="form-row">
          <textarea className="grow" rows={2} placeholder={'헤더 (선택, 줄마다 이름=값)  예) Authorization=Bearer ${secret:MCP_TOKEN}'}
            value={headers} onChange={(e) => setHeaders(e.target.value)} />
        </div>
      </>}
      <div className="form-row">
        <label className="small muted">도구 시간 제한(초) <input type="number" min={5} max={3600} style={{ width: 80 }} value={b.timeout}
          onChange={(e) => set('timeout', Number(e.target.value) || 600)} /></label>
        <input type="text" className="grow" placeholder="읽기로 칠 도구 (선택, 쉼표) — 서버가 읽기라고 알려 주지 않은 조회 도구" value={reads}
          onChange={(e) => setReads(e.target.value)} />
      </div>
      <div className="form-row" style={{ justifyContent: 'flex-end' }}>
        <button type="button" className="btn" onClick={onDone}>취소</button>
        <button type="button" className="btn primary" disabled={!b.name?.trim()} onClick={save}>{editing ? '저장' : '등록'}</button>
      </div>
    </div>
  );
}

function ProbeResult({ r }: { r: Probe }) {
  if (!r.ok) return <div className="notice error" style={{ marginTop: 8 }}><span className="msg">연결 실패: {r.error}</span></div>;
  return (
    <div style={{ marginTop: 8 }}>
      <div className="small">연결됨{r.server ? ` · ${r.server}` : ''} · 도구 {r.tools?.length ?? 0}개</div>
      {r.instructions && <div className="muted small">서버 안내: {r.instructions}</div>}
      <ul className="mcp-tools">
        {(r.tools ?? []).map((t) => (
          <li key={t.name}>
            <Badge kind={t.read ? 'read' : 'send'}>{t.read ? '읽기' : '승인'}</Badge> <b>{t.name}</b>
            <span className="muted small"> — {t.description}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

export function McpCard({ servers, apis }: { servers: Info[]; apis: Schemas['ApiInfo'][] }) {
  const ui = useUi();
  const act = useAction();
  const [adding, setAdding] = useState(false);
  const [editing, setEditing] = useState('');
  const [busy, setBusy] = useState('');
  const [probes, setProbes] = useState<Record<string, Probe>>({});
  const test = async (name: string) => {
    setBusy(name);
    try { const r = await api.mcp.test(name); setProbes((p) => ({ ...p, [name]: r })); } catch (e) { ui.error(e); }
    setBusy('');
  };
  const remove = async (m: Info) => {
    if (await ui.confirm({ title: 'MCP 서버를 지울까요?', message: `'${m.name}' 등록을 지웁니다. 이 서버를 쓰는 용도·하네스에서는 그 도구 없이 실행됩니다.`,
      confirmText: '지우기', danger: true })) act(() => api.mcp.remove(m.name));
  };
  return (
    <div className="card wide">
      <div className="card-head">
        <span className="title">MCP 서버</span><span className="spacer" />
        {!adding && <button type="button" className="btn" onClick={() => { setAdding(true); setEditing(''); }}>＋ MCP 서버 추가</button>}
      </div>
      <div className="muted small" style={{ marginTop: 4 }}>
        에이전트가 도구를 빌려 쓰는 서버입니다 (에이전트가 MCP 의 바깥쪽). 용도의 도구에 'mcp__이름' 을 넣거나 하네스 AGENT.md 머리말에
        'mcp: [이름]' 을 적으면 그 실행에 붙습니다. 서버가 읽기라고 알린 도구만 바로 실행하고, 나머지는 실행 전에 승인을 묻습니다.
        로컬 모델 · API 모델 · CLI 가 같은 서버를 씁니다.
      </div>
      {adding && <McpForm initial={blank()} apis={apis} editing={false} onDone={() => setAdding(false)} />}
      {servers.length === 0 && !adding && <div className="muted small" style={{ marginTop: 10 }}>아직 등록된 MCP 서버가 없습니다.</div>}
      {servers.map((m) => (
        <div key={m.name} className="item">
          <div className="card-head">
            <span className="title">{m.name}</span>{m.title && <span className="muted small">{m.title}</span>}<span className="spacer" />
            <Chip>{m.transport === 'http' ? 'HTTP' : 'stdio'}</Chip>
            {m.api && <Chip>사내 API {m.api}</Chip>}
            {!m.enabled ? <Badge kind="fail">꺼짐</Badge> : m.connected ? <Badge kind="ok">연결됨 · 도구 {m.tools}</Badge> : <Chip>처음 쓸 때 연결</Chip>}
            <button type="button" className="btn" disabled={busy === m.name || !m.enabled} onClick={() => test(m.name)}>{busy === m.name ? '연결 중…' : '연결 시험'}</button>
            {m.managed && <>
              <button type="button" className="btn" onClick={() => act(() => api.mcp.update(m.name, { ...fromInfo(m), enabled: !m.enabled }))}>{m.enabled ? '끄기' : '켜기'}</button>
              <button type="button" className="btn" onClick={() => { setEditing(editing === m.name ? '' : m.name); setAdding(false); }}>고치기</button>
              <button type="button" className="btn" onClick={() => remove(m)}>지우기</button>
            </>}
          </div>
          <div className="muted small">
            {m.description && <>{m.description} · </>}
            {m.transport === 'http' ? m.url : [m.command, ...(m.args ?? [])].join(' ')}
            {' · '}시간 제한 {m.timeout}초 · 도구 이름 mcp__{m.name}__…
          </div>
          {editing === m.name && <McpForm initial={fromInfo(m)} apis={apis} editing onDone={() => setEditing('')} />}
          {probes[m.name] && <ProbeResult r={probes[m.name]} />}
        </div>
      ))}
    </div>
  );
}
