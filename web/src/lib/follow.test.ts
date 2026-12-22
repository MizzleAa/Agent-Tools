import { describe, expect, it } from 'vitest';
import { keepFollowing } from './follow';

const view = 600;   // 대화 칸의 높이

describe('keepFollowing — 맨 아래(가장 최근)를 따라갈지', () => {
  it('이미지가 늦게 떠서 아래가 길어진 것은 위로 올린 것이 아니다', () => {
    // 맨 아래(top 1400 = 2000 - 600)를 보던 중 그림 10장이 떠서 높이가 2000 → 3900
    expect(keepFollowing(true, 1400, { top: 1400, height: 3900, view })).toBe(true);
    // 브라우저가 보던 자리를 지키려고 스크롤을 내려 줄 때도 (scroll anchoring)
    expect(keepFollowing(true, 1400, { top: 1780, height: 3900, view })).toBe(true);
  });
  it('승인 창이 열려 칸이 줄어도 계속 따라간다', () => {
    expect(keepFollowing(true, 1400, { top: 1400, height: 2000, view: 220 })).toBe(true);
  });
  it('위로 올리면 멈춘다 — 조금만 올려도', () => {
    expect(keepFollowing(true, 1400, { top: 1300, height: 2000, view })).toBe(false);
    expect(keepFollowing(true, 1400, { top: 200, height: 2000, view })).toBe(false);
  });
  it('위를 읽는 동안 새 내용이 붙어도 끌어내리지 않는다', () => {
    expect(keepFollowing(false, 200, { top: 200, height: 5000, view })).toBe(false);
    expect(keepFollowing(false, 200, { top: 500, height: 5000, view })).toBe(false);   // 내려오는 중이지만 아직 멀다
  });
  it('다시 맨 아래로 내려오면 이어서 따라간다', () => {
    expect(keepFollowing(false, 4000, { top: 4300, height: 5000, view })).toBe(true);
  });
  it('내용이 줄어 스크롤이 밀려 올라간 것(카드 접힘)은 위로 올린 것이 아니다', () => {
    expect(keepFollowing(true, 1400, { top: 900, height: 1500, view })).toBe(true);
  });
});
