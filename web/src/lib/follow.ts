// 대화 화면의 스크롤: 맨 아래(가장 최근)를 보고 있으면 새 내용을 따라가고, 사용자가 위로 올리면 멈춘다.

/** 스크롤되는 칸의 지금 모양: scrollTop · scrollHeight · clientHeight */
export interface ScrollBox { top: number; height: number; view: number }

/** 스크롤이 움직인 뒤에도 맨 아래를 따라갈지 (was = 지금까지 따라가고 있었는지, before = 그 전의 top).
 *  '맨 아래에서 얼마나 떨어졌나'만 보면, 그림이 늦게 떠서 아래가 길어진 것을 사용자가 위로 올린 것으로 착각한다 → 위로 움직였는지를 본다. */
export function keepFollowing(was: boolean, before: number, now: ScrollBox): boolean {
  const gap = now.height - now.top - now.view;
  if (now.top < before - 2) return gap < 24;   // 위로 올렸다 → 멈춘다 (내용이 줄어 밀려 올라가 맨 아래에 붙은 것은 빼고)
  return was || gap < 240;                     // 맨 아래 가까이 내려오면 다시 따라간다
}
