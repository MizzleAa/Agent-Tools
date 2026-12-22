import { useCallback, useEffect, useLayoutEffect, useRef } from 'react';
import { keepFollowing } from '@/lib/follow';

/** 맨 아래(가장 최근)를 따라가는 스크롤 칸. <div ref={box} onScroll={onScroll}> 에 붙인다.
 *  content 가 바뀔 때뿐 아니라, 그림이 늦게 뜨거나 승인 창이 열려 크기만 바뀔 때도 따라간다. 사용자가 위로 올리면 멈춘다.
 *  follow() = 다시 따라가기 (보낼 때). which = 어느 대화인지 — 다른 대화를 열면 처음부터 따라간다. */
export function useFollow(content: unknown, which?: unknown) {
  const box = useRef<HTMLDivElement>(null);
  const on = useRef(true);
  const top = useRef(0);
  const down = useCallback(() => {
    const el = box.current;
    if (!el || !on.current) return;
    el.scrollTop = el.scrollHeight;
    top.current = el.scrollTop;
  }, []);

  useLayoutEffect(() => { on.current = true; }, [which]);
  useLayoutEffect(down, [content, which, down]);
  useEffect(() => {
    const el = box.current;
    if (!el) return;
    const size = new ResizeObserver(down);
    const watch = () => { size.disconnect(); size.observe(el); for (const child of el.children) size.observe(child); };
    const kids = new MutationObserver(watch);   // 새 대화가 시작돼 안쪽 칸이 새로 생기면 그것을 본다
    watch();
    kids.observe(el, { childList: true });
    return () => { size.disconnect(); kids.disconnect(); };
  }, [down]);

  const onScroll = useCallback(() => {
    const el = box.current;
    if (!el) return;
    on.current = keepFollowing(on.current, top.current, { top: el.scrollTop, height: el.scrollHeight, view: el.clientHeight });
    top.current = el.scrollTop;
  }, []);
  const follow = useCallback(() => { on.current = true; down(); }, [down]);
  return { box, onScroll, follow };
}
