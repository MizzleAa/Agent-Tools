// 하네스 맵의 순수 계산 (화면은 HarnessMap.tsx): 칸 나누기 · 고른 노드와 이어진 길 찾기
import type { Schemas } from '@/api';

export type MapNode = Schemas['MapNode'];
export type MapEdge = Schemas['MapEdge'];

export const COLUMNS: { title: string; kinds: MapNode['kind'][] }[] = [
  { title: '하네스', kinds: ['harness'] },
  { title: '명령 · 워크플로 · 자료', kinds: ['command', 'workflow', 'docs'] },
  { title: '용도', kinds: ['role'] },
  { title: '도구', kinds: ['tool'] },
  { title: 'MCP 서버', kinds: ['server'] },
];

/** 칸마다 노드 (비는 칸은 뺀다). 앞 칸에서 이어지는 자리의 평균 순서로 늘어놓아 선이 덜 엉킨다 */
export function columns(nodes: MapNode[], edges: MapEdge[]): { title: string; nodes: MapNode[] }[] {
  const at = new Map<string, number>();
  return COLUMNS.map((c) => {
    const mine = c.kinds.flatMap((k) => nodes.filter((n) => n.kind === k));
    const rank = (n: MapNode) => {
      const from = edges.filter((e) => e.target === n.id && at.has(e.source)).map((e) => at.get(e.source)!);
      return from.length ? from.reduce((a, b) => a + b, 0) / from.length : Infinity;
    };
    const ranks = new Map(mine.map((n) => [n.id, rank(n)]));
    const list = c.kinds.length > 1 ? mine
      : mine.sort((a, b) => (ranks.get(a.id)! === ranks.get(b.id)! ? 0 : ranks.get(a.id)! - ranks.get(b.id)!));
    list.forEach((n, i) => at.set(n.id, (i + 0.5) / list.length));   // 칸마다 개수가 달라 비율로 견준다
    return { title: c.title, nodes: list };
  }).filter((c) => c.nodes.length);
}

/** 고른 노드로 들어오는 길 전부 + 나가는 길 전부 (옆 가지로는 번지지 않는다) */
export function reach(edges: MapEdge[], id: string): { nodes: Set<string>; edges: Set<string> } {
  const nodes = new Set([id]);
  const on = new Set<string>();
  const walk = (start: string, a: 'source' | 'target', b: 'source' | 'target') => {
    const seen = new Set([start]);
    const queue = [start];
    for (let x = queue.pop(); x !== undefined; x = queue.pop()) {
      for (const e of edges) {
        if (e[a] !== x) continue;
        on.add(`${e.source}>${e.target}`);
        nodes.add(e[b]);
        if (!seen.has(e[b])) { seen.add(e[b]); queue.push(e[b]); }
      }
    }
  };
  walk(id, 'source', 'target');
  walk(id, 'target', 'source');
  return { nodes, edges: on };
}
