// 상자(data-id) 사이를 잇는 선 — 워크플로 흐름도(FlowDiagram)와 하네스 맵(HarnessMap)이 같이 쓴다
import { type RefObject, useLayoutEffect, useState } from 'react';

export interface Line { key: string; from: string; to: string; d: string }

/** wrap 안의 상자 위치를 재어 [앞, 뒤] 마다 곡선 + 화살촉을 만든다. sig 가 바뀌거나 크기가 달라지면 다시 그린다 */
export function useFlowLines(wrap: RefObject<HTMLElement | null>, edges: [string, string][], sig: string): Line[] {
  const [lines, setLines] = useState<Line[]>([]);
  useLayoutEffect(() => {
    const el = wrap.current;
    if (!el) return;
    const draw = () => {
      const base = el.getBoundingClientRect();
      const boxes = new Map([...el.querySelectorAll<HTMLElement>('[data-id]')].map((b) => [b.dataset.id, b.getBoundingClientRect()]));
      const out: Line[] = [];
      for (const [from, to] of edges) {
        const s = boxes.get(from), t = boxes.get(to);
        if (!s || !t) continue;
        const x1 = s.right - base.left, y1 = s.top + s.height / 2 - base.top, x2 = t.left - base.left, y2 = t.top + t.height / 2 - base.top;
        const mid = (x1 + x2) / 2;
        out.push({ key: `${from}>${to}`, from, to,
          d: `M${x1},${y1} C${mid},${y1} ${mid},${y2} ${x2 - 6},${y2} M${x2 - 7},${y2 - 4} L${x2},${y2} L${x2 - 7},${y2 + 4}` });
      }
      setLines(out);
    };
    draw();
    const ro = new ResizeObserver(draw);
    ro.observe(el);
    return () => ro.disconnect();
  }, [sig]);   // eslint-disable-line react-hooks/exhaustive-deps
  return lines;
}
