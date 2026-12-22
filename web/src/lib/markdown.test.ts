import { describe, expect, it } from 'vitest';
import { hasTable, nestItems, parseInline, parseMarkdown } from './markdown';

describe('parseMarkdown', () => {
  it('제목·목록·표·코드·인용·문단을 나눈다', () => {
    const md = '## 결과: 완료\n\n- 하나\n  이어지는 줄\n- 둘\n\n| # | 요구 |\n|---|---|\n| 1 | 저장 |\n\n```py\nprint(1)\n```\n\n> 인용\n\n끝 문단';
    expect(parseMarkdown(md).map((b) => b.t)).toEqual(['h', 'list', 'table', 'code', 'quote', 'p']);
    const list = parseMarkdown(md)[1];
    expect(list.t === 'list' && list.items[0].lines).toEqual(['하나', '이어지는 줄']);
    const table = parseMarkdown(md)[2];
    expect(table.t === 'table' && table.rows).toEqual([['1', '저장']]);
  });

  it('이 PC 의 파일을 가리키는 링크는 이름만 보이고 경로는 따로 (브라우저는 file:// 를 열지 못한다)', () => {
    expect(parseInline('표를 [note.md](file:///C:/work/12%EC%9B%94%20%EC%9E%91%EC%97%85/note.md)에 저장')).toEqual([
      { t: 'text', v: '표를 ' }, { t: 'file', path: 'C:/work/12월 작업/note.md', label: 'note.md' }, { t: 'text', v: '에 저장' }]);
    expect(parseInline('[`run.py`](file:///C:/Program Files (x86)/a/run.py#L10-L12)')).toEqual([
      { t: 'file', path: 'C:/Program Files (x86)/a/run.py#L10-L12', label: 'run.py' }]);
    expect(parseInline('[깨진 글자](file:///home/a%ZZ.txt)')).toEqual([{ t: 'file', path: '/home/a%ZZ.txt', label: '깨진 글자' }]);
    expect(parseInline('[다른 주소](javascript:alert(1))')).toEqual([{ t: 'text', v: '[다른 주소](javascript:alert(1))' }]);
  });

  it('HTML 은 해석하지 않고 글자 그대로 둔다', () => {
    const [p] = parseMarkdown('<img src=x onerror=alert(1)>');
    expect(p).toEqual({ t: 'p', lines: ['<img src=x onerror=alert(1)>'] });
  });
});

describe('표', () => {
  const table = (md: string) => {
    const t = parseMarkdown(md).find((b) => b.t === 'table');
    if (t?.t !== 'table') throw new Error('표가 없음');
    return t;
  };

  it('글 바로 아래(빈 줄 없이) 쓴 표도 표다 — 표 다음 글은 문단', () => {
    const md = '일별 이미지입니다:\n| 날짜 | 전체 |\n|---|---|\n| 2026-12-17 | 10 |\n※ 보이는 것만 셌습니다';
    expect(parseMarkdown(md).map((b) => b.t)).toEqual(['p', 'table', 'p']);
    expect(table(md).rows).toEqual([['2026-12-17', '10']]);
  });

  it('숫자만 있는 열은 오른쪽, 날짜 · 이름은 그대로 (빈 칸 · - 는 세지 않는다)', () => {
    const md = '| 날짜 | 수 | 불량률 | 라벨 | 빈 열 |\n|---|---|---|---|---|\n| 2026-12-17 | 1,234장 | 34.2% | Dent 2 | - |\n| 2026-12-18 | - | **0.5%** | 7 (12%) | |';
    expect(table(md).align).toEqual(['', 'right', 'right', '', '']);
  });

  it("구분 줄의 ':' 이 있으면 그대로 따른다", () => {
    expect(table('| a | b | c | d |\n|:--|:-:|--:|---|\n| 1 | 2 | x | y |').align).toEqual(['left', 'center', 'right', '']);
  });

  it("칸 안의 '\\|' 와 `a|b` 는 칸을 나누지 않고, 칸 수가 달라도 글이 사라지지 않는다", () => {
    const t = table('| 이름 | 값 |\n|---|---|\n| a \\| b | `x|y` |\n| 하나 |\n| 하나 | 둘 | 셋 |');
    expect(t.rows).toEqual([['a | b', '`x|y`'], ['하나', ''], ['하나', '둘 | 셋']]);
  });

  it('목록 항목 아래 들여 쓴 표도 표로, 목록은 번호를 이어 간다', () => {
    const blocks = parseMarkdown('1. 첫째\n   | a | b |\n   |---|---|\n   | 1 | 2 |\n2. 둘째');
    expect(blocks.map((b) => b.t)).toEqual(['list', 'table', 'list']);
    expect(blocks[2].t === 'list' && blocks[2].start).toBe(2);
  });

  it("'|' 가 있어도 구분 줄이 없으면 표가 아니다", () => {
    expect(hasTable('ls | grep a\ncat b | wc -l')).toBe(false);
    expect(hasTable('a | b\n---\nc')).toBe(false);
    expect(hasTable('결과\r\n| a | b |\r\n|---|---|\r\n| 1 | 2 |')).toBe(true);
    expect(parseMarkdown('|\n|---|\n|').length).toBeGreaterThan(0);   // 이상한 글에도 멈추지 않는다
  });
});

describe('parseInline', () => {
  it('코드·굵게·링크·주소·기울임', () => {
    expect(parseInline('`a` **b** [c](https://x.y) https://z.w *e*').map((n) => n.t))
      .toEqual(['code', 'text', 'strong', 'text', 'link', 'text', 'link', 'text', 'em']);
  });
  it('번호 목록 안의 하위 번호 목록은 바깥 번호를 이어받지 않고 1 부터 (위 항목 아래로 묶는다)', () => {
    const md = '3. **E-221 조치 순서:**\n   1. 밸브 확인\n   2. 필터 확인\n4. 다음 질문';
    const list = parseMarkdown(md)[0];
    expect(list.t === 'list' && list.start).toBe(3);
    const nested = list.t === 'list' ? nestItems(list.items) : [];
    expect(nested.map((n) => [n.item.lines[0], n.subs.map((s) => [s.num, s.lines[0]])])).toEqual([
      ['**E-221 조치 순서:**', [[1, '밸브 확인'], [2, '필터 확인']]], ['다음 질문', []]]);
    expect(nested[0].subs[0].ordered).toBe(true);
    expect(nestItems([{ sub: true, lines: ['a'] }]).length).toBe(1);   // 하위 항목으로 시작하면 그대로
  });
  it('javascript: 같은 주소는 링크로 만들지 않는다', () => {
    expect(parseInline('[x](javascript:alert(1))').every((n) => n.t === 'text')).toBe(true);
  });
});
