// 설정 › 하네스 › 맵: 명령 · 워크플로 → 용도 → 도구 → MCP 서버, 자료를 노드 · 선으로. 노드를 누르면 이어진 길만 밝아지고 아래에 설명 · 여는 단추.
import { useCallback, useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { api, type Schemas } from '@/api';
import { localSet } from '@/lib/storage';
import { Section } from '@/ui/form';
import { useUi } from '@/ui/UiProvider';
import { useFlowLines } from './flowLines';
import { columns, type MapNode, reach } from './mapGraph';

const ICON: Record<MapNode['kind'], string> = { harness: '📌', command: '', workflow: '⛓', docs: '📁', role: '👤', tool: '', server: '🔌' };
const KIND: Record<MapNode['kind'], string> = { harness: '하네스', command: '명령', workflow: '워크플로', docs: '자료', role: '용도', tool: '도구', server: 'MCP 서버' };
const ACCESS = { read: '읽기', approve: '승인', '': '' } as const;

export function HarnessMap({ scope, onOpen }: { scope: string; onOpen: (path: string) => void }) {
  const ui = useUi();
  const navigate = useNavigate();
  const [map, setMap] = useState<Schemas['HarnessMap'] | null>(null);
  const [busy, setBusy] = useState(false);
  const [sel, setSel] = useState('');
  const wrap = useRef<HTMLDivElement>(null);
  const load = useCallback(async (probe = false) => {
    setBusy(true);
    try { setMap(await api.harness.map(scope, probe)); } catch (e) { ui.error(e); } finally { setBusy(false); }
  }, [ui, scope]);
  useEffect(() => { void load(); }, [load]);
  const lines = useFlowLines(wrap, (map?.edges ?? []).map((e) => [e.source, e.target]), JSON.stringify(map));
  if (!map) return <div className="muted">불러오는 중…</div>;

  const node = map.nodes.find((n) => n.id === sel);
  const on = node ? reach(map.edges, node.id) : null;
  const bad = map.nodes.filter((n) => n.problem);
  const unknown = map.nodes.some((n) => n.kind === 'tool' && !n.access && !n.problem);
  const cls = (n: MapNode) => `hmap-node k-${n.kind}${n.problem ? ' bad' : ''}${n.id === sel ? ' sel' : ''}${on && !on.nodes.has(n.id) ? ' dim' : ''}`;
  const openFile = (path: string, inScope: string) => (inScope === scope ? onOpen(path)
    : navigate(`/settings/harness${inScope ? `/${inScope}` : ''}?open=${encodeURIComponent(path)}`));
  const use = (n: MapNode) => {   // 대화 입력창에 명령을 채워 둔다 (보내기는 사용자가)
    if (scope) localSet('harness', scope);
    navigate('/', { state: { draft: `${n.title} ` } });
  };
  return (
    <Section title={`'${map.title}' 하네스 맵`} right={<>
      {unknown && <button type="button" className="btn small-btn" disabled={busy} onClick={() => load(true)}
        title="MCP 서버를 띄워 도구 설명과 읽기 · 승인 구분을 가져오고, 없는 도구를 찾습니다">MCP 연결해 도구 확인</button>}
      <button type="button" className="btn small-btn" disabled={busy} onClick={() => load()}>{busy ? '읽는 중…' : '새로 읽기'}</button></>}
      help="노드를 누르면 이어진 길만 밝아집니다. 도구의 '승인'은 실행 전에 승인을 물을 수 있는 도구입니다.">
      {bad.length > 0 && (
        <div className="notice error" style={{ marginTop: 10 }}><span className="msg">끊긴 곳 {bad.length}개: {bad.map((n) => `${n.title} — ${n.problem}`).join(' / ')}</span></div>
      )}
      <div className="hmap-scroll">
        <div className="hmap" ref={wrap} onClick={(e) => { if (!(e.target as HTMLElement).closest('.hmap-node')) setSel(''); }}>
          {columns(map.nodes, map.edges).map((c) => (
            <div key={c.title} className={`hmap-col${c.title === '하네스' ? ' narrow' : ''}`}>
              <div className="hmap-head">{c.title} {c.nodes.length > 1 && c.nodes.length}</div>
              <div className="hmap-nodes">
              {c.nodes.map((n) => (
                <button key={n.id} type="button" data-id={n.id} className={cls(n)} aria-pressed={n.id === sel} title={[n.title, n.problem || n.description].filter(Boolean).join('\n')}
                  onClick={() => setSel(n.id === sel ? '' : n.id)}>
                  {ICON[n.kind] && <span aria-hidden>{ICON[n.kind]}</span>}
                  <span className="t">{n.title}</span>
                  {n.problem ? <span className="a">⚠</span> : ACCESS[n.access] && <span className="a">{ACCESS[n.access]}</span>}
                  {n.kind === 'docs' && <span className="a">{n.items.length}</span>}
                </button>
              ))}
              </div>
            </div>
          ))}
          <svg className="flow-lines" aria-hidden>
            {lines.map((l) => <path key={l.key} d={l.d} className={on ? (on.edges.has(l.key) ? 'on' : 'dim') : undefined} />)}
          </svg>
        </div>
      </div>
      {!node ? <div className="muted small" style={{ marginTop: 10 }}>노드를 누르면 여기에 설명이 나옵니다.</div> : (
        <div className="hmap-info" aria-live="polite">
          <b>{node.title}</b> <span className="chip">{KIND[node.kind]}</span>{' '}
          {ACCESS[node.access] && <span className={`chip${node.access === 'approve' ? ' warn' : ''}`}>{ACCESS[node.access]}</span>}
          {node.problem && <div className="notice error" style={{ marginTop: 8 }}><span className="msg">{node.problem}</span></div>}
          {node.description && <div className="hmap-detail">{node.description}</div>}
          {node.note && <div className="muted small" style={{ marginTop: 4 }}>{node.note}</div>}
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, marginTop: 8 }}>
            {node.kind === 'command' && <button type="button" className="btn primary small-btn" onClick={() => use(node)}>대화에서 쓰기</button>}
            {node.path && <button type="button" className="btn small-btn" onClick={() => openFile(node.path, node.scope)}>파일 고치기</button>}
            {node.kind === 'role' && !node.path && !node.problem && <button type="button" className="btn small-btn" onClick={() => navigate(`/settings/p/${node.title}`)}>용도 설정 열기</button>}
            {node.kind === 'workflow' && <button type="button" className="btn small-btn" onClick={() => navigate(`/settings/w/${node.title}`)}>워크플로 열기</button>}
            {node.kind === 'server' && <button type="button" className="btn small-btn" onClick={() => navigate('/status')}>상태 · 연결 열기</button>}
            {node.items.map((d) => <button key={d.path} type="button" className="btn small-btn" onClick={() => openFile(d.path, node.scope)}>{d.title}</button>)}
          </div>
        </div>
      )}
    </Section>
  );
}
