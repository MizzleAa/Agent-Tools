import { describe, expect, it } from 'vitest';
import { columns, type MapNode, reach } from './mapGraph';

const n = (id: string, kind: MapNode['kind']): MapNode => ({ id, kind, title: id, description: '', path: '', scope: '', access: '', problem: '', note: '', items: [] });
const e = (source: string, target: string) => ({ source, target });
const nodes = [n('h', 'harness'), n('c1', 'command'), n('c2', 'command'), n('d', 'docs'), n('r2', 'role'), n('r1', 'role'), n('t1', 'tool'), n('t2', 'tool'), n('s', 'server')];
const edges = [e('h', 'c1'), e('h', 'c2'), e('h', 'd'), e('c1', 'r1'), e('c2', 'r2'), e('r1', 't1'), e('r2', 't2'), e('t1', 's'), e('t2', 's')];

describe('하네스 맵', () => {
  it('칸을 나누고, 앞 칸 순서를 따라 늘어놓고, 빈 칸은 뺀다', () => {
    expect(columns(nodes, edges).map((c) => c.nodes.map((x) => x.id))).toEqual([['h'], ['c1', 'c2', 'd'], ['r1', 'r2'], ['t1', 't2'], ['s']]);
    expect(columns([n('h', 'harness'), n('r', 'role')], [e('h', 'r')]).map((c) => c.title)).toEqual(['하네스', '용도']);
  });

  it('고른 노드의 앞 · 뒤 길만 — 옆 가지로 번지지 않는다', () => {
    const r = reach(edges, 'r1');
    expect([...r.nodes].sort()).toEqual(['c1', 'h', 'r1', 's', 't1']);
    expect(r.edges.has('t2>s')).toBe(false);
    expect(reach(edges, 's').nodes.has('c2')).toBe(true);
    expect(reach([e('a', 'b'), e('b', 'a')], 'a').nodes.size).toBe(2);   // 돌아도 멈춘다
  });
});
