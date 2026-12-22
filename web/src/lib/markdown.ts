// 작은 마크다운 파서 (모델 답·보고서용). HTML 은 해석하지 않는다 — 결과는 글자 그대로 React 로 그린다 (안전).
// 지원: 제목(#~####), 문단, 목록(-, 1.), 들여쓴 이어지는 줄, 표, 인용, 코드 블록, 가로줄, `코드`, **굵게**, *기울임*, 링크

export type Inline =
  | { t: 'text'; v: string }
  | { t: 'code'; v: string }
  | { t: 'strong'; c: Inline[] }
  | { t: 'em'; v: string }
  | { t: 'link'; href: string; label: string }
  | { t: 'file'; path: string; label: string };   // 이 PC 의 파일 — 브라우저가 file:// 를 열지 못하니 링크로 그리지 않는다

/** 칸 맞춤 — '' 는 정하지 않음(왼쪽) */
export type Align = '' | 'left' | 'center' | 'right';

export type Block =
  | { t: 'code'; lang: string; code: string }
  | { t: 'h'; level: number; text: string }
  | { t: 'hr' }
  | { t: 'table'; header: string[]; align: Align[]; rows: string[][] }
  | { t: 'quote'; blocks: Block[] }
  | { t: 'list'; ordered: boolean; start: number; items: ListItem[] }
  | { t: 'p'; lines: string[] };

/** 목록 항목. sub = 들여쓴 하위 항목 (ordered · num 은 그 항목의 표시 — '1.' 이면 번호 목록의 1) */
export interface ListItem { sub: boolean; lines: string[]; ordered?: boolean; num?: number }

/** 하위 항목을 바로 위 항목 아래로 묶는다 — 번호 목록 안의 하위 번호 목록이 바깥 번호를 이어받지 않게 (1. → 1. 2. 3.) */
export function nestItems(items: ListItem[]): { item: ListItem; subs: ListItem[] }[] {
  const out: { item: ListItem; subs: ListItem[] }[] = [];
  for (const it of items) {
    if (it.sub && out.length && !out[out.length - 1].item.sub) out[out.length - 1].subs.push(it);
    else out.push({ item: it, subs: [] });   // 목록이 하위 항목으로 시작하면 그대로 둔다
  }
  return out;
}

const INLINE = /(`[^`\n]+`)|(\*\*[^*\n]+\*\*)|(\[[^\]\n]+\]\((https?:\/\/[^)\s]+)\))|(https?:\/\/[^\s<>()]*[^\s<>().,!?;:'"])|(\*[^*\s][^*\n]*\*)|(\[[^\]\n]+\]\(file:\/\/(\/(?:[^()\n]|\([^()\n]*\))+)\))/g;
const LIST = /^(\s*)([-*+]|\d+[.)])\s+(.*)$/;
const TABLE_SEP = /^\s*\|?\s*:?-+:?\s*(\|\s*:?-+:?\s*)*\|?\s*$/;
const FENCE = /^\s*```\s*([\w+#.-]*)/;
const HR = /^\s*(---|\*\*\*|___)\s*$/;

/** file:// 주소의 경로 → 사람이 읽는 경로 ('/C:/a%20b' → 'C:/a b') */
function filePath(p: string): string {
  let out = p;
  try { out = decodeURIComponent(p); } catch { /* 잘못된 % 는 그대로 */ }
  return out.replace(/^\/(?=[A-Za-z]:)/, '');
}

export function parseInline(text: string): Inline[] {
  const out: Inline[] = [];
  let last = 0;
  for (const m of text.matchAll(INLINE)) {
    const at = m.index ?? 0;
    if (at > last) out.push({ t: 'text', v: text.slice(last, at) });
    const tok = m[0];
    if (m[1]) out.push({ t: 'code', v: tok.slice(1, -1) });
    else if (m[2]) out.push({ t: 'strong', c: parseInline(tok.slice(2, -2)) });
    else if (m[3]) out.push({ t: 'link', href: m[4], label: tok.slice(1, tok.indexOf('](')) });
    else if (m[5]) out.push({ t: 'link', href: tok, label: tok });
    else if (m[6]) out.push({ t: 'em', v: tok.slice(1, -1) });
    else if (m[7]) out.push({ t: 'file', path: filePath(m[8]), label: tok.slice(1, tok.indexOf('](')).replace(/`/g, '') });
    last = at + tok.length;
  }
  if (last < text.length) out.push({ t: 'text', v: text.slice(last) });
  return out;
}

const blockStart = (l: string) => FENCE.test(l) || /^#{1,4}\s/.test(l) || LIST.test(l) || /^\s*>/.test(l) || HR.test(l);

/** 표 한 줄 → 칸들. '\|' 와 `코드` 안의 '|' 는 칸을 나누지 않는다. */
function cells(line: string): string[] {
  const l = line.trim();
  const out: string[] = [];
  let buf = '';
  for (let i = l.startsWith('|') ? 1 : 0; i < l.length; i++) {
    if (l[i] === '\\' && l[i + 1] === '|') { buf += '|'; i++; continue; }
    if (l[i] === '|') { out.push(buf.trim()); buf = ''; continue; }
    const end = l[i] === '`' ? l.indexOf('`', i + 1) : -1;
    if (end > 0) { buf += l.slice(i, end + 1).replace(/\\\|/g, '|'); i = end; continue; }
    buf += l[i];
  }
  if (buf.trim() || !l.endsWith('|')) out.push(buf.trim());
  return out;
}

/** 여기서 표가 시작하는지: 머리 줄 + '|---|---|' 줄 (바로 위에 글이 붙어 있어도 표다) */
const tableStart = (lines: string[], i: number) =>
  lines[i].includes('|') && lines[i].trim() !== '|' && i + 1 < lines.length && lines[i + 1].includes('|') && TABLE_SEP.test(lines[i + 1]);

/** 표가 들어 있는 글인지 (도구 결과를 표로 그릴지 정할 때) */
export const hasTable = (src: string) => {
  const lines = src.split(/\r\n?|\n/);
  return lines.some((_, i) => tableStart(lines, i));
};

// 숫자 칸: 1,234 · 98.5% · +3 · 117장 · 0.4초 · 12 (34%)
const NUMBER = /^[-+±~]?\s?\d[\d,]*(?:\.\d+)?\s?(?:%p?|장|개|건|명|회|번|배|원|초|분|시간|일|ms|s|px|[KMG]?B)?(?:\s?\([-+]?[\d.,]+%?p?\))?$/i;
const BLANK = /^(?:[-–—]|n\/a)?$/i;

/** 열마다 맞춤: 구분 줄의 ':' 가 먼저, 없으면 숫자만 있는 열은 오른쪽 */
function alignOf(sep: string[], rows: string[][], cols: number): Align[] {
  return Array.from({ length: cols }, (_, j) => {
    const s = sep[j] ?? '';
    if (s.endsWith(':')) return s.startsWith(':') ? 'center' : 'right';
    if (s.startsWith(':')) return 'left';
    const values = rows.map((r) => r[j].replace(/[*`]/g, '').trim()).filter((v) => !BLANK.test(v));
    return values.length > 0 && values.every((v) => NUMBER.test(v)) ? 'right' : '';
  });
}

export function parseMarkdown(src: string): Block[] {
  const lines = (src || '').replace(/\r\n?/g, '\n').split('\n');
  const out: Block[] = [];
  let i = 0;
  while (i < lines.length) {
    const line = lines[i];
    if (!line.trim()) { i++; continue; }
    const fence = line.match(FENCE);
    if (fence) {
      const buf: string[] = [];
      i++;
      while (i < lines.length && !/^\s*```\s*$/.test(lines[i])) buf.push(lines[i++]);
      i++;
      out.push({ t: 'code', lang: fence[1], code: buf.join('\n') });
      continue;
    }
    const head = line.match(/^(#{1,4})\s+(.*)$/);
    if (head) { out.push({ t: 'h', level: head[1].length, text: head[2] }); i++; continue; }
    if (HR.test(line)) { out.push({ t: 'hr' }); i++; continue; }
    if (tableStart(lines, i)) {
      const header = cells(line);
      const sep = cells(lines[i + 1]);
      const cols = header.length;
      i += 2;
      const rows: string[][] = [];
      while (i < lines.length && lines[i].includes('|')) {   // 칸 수가 다르면 머리 줄에 맞춘다 (남는 칸은 마지막 칸에 — 글이 사라지지 않게)
        const r = cells(lines[i++]);
        rows.push(r.length > cols ? [...r.slice(0, cols - 1), r.slice(cols - 1).join(' | ')] : [...r, ...Array<string>(cols - r.length).fill('')]);
      }
      out.push({ t: 'table', header, align: alignOf(sep, rows, cols), rows });
      continue;
    }
    if (/^\s*>/.test(line)) {
      const buf: string[] = [];
      while (i < lines.length && /^\s*>/.test(lines[i])) buf.push(lines[i++].replace(/^\s*>\s?/, ''));
      out.push({ t: 'quote', blocks: parseMarkdown(buf.join('\n')) });
      continue;
    }
    const first = line.match(LIST);
    if (first) {
      const ordered = /\d/.test(first[2]);
      const items: ListItem[] = [];
      while (i < lines.length) {
        const m = lines[i].match(LIST);
        if (m) { items.push({ sub: m[1].length >= 2, lines: [m[3]], ordered: /\d/.test(m[2]), num: parseInt(m[2], 10) || 1 }); i++; continue; }
        if (tableStart(lines, i)) break;   // 항목 아래 (들여) 쓴 표
        if (lines[i].trim() && /^\s{2,}/.test(lines[i]) && items.length) {   // 들여쓴 이어지는 줄
          items[items.length - 1].lines.push(lines[i].trim());
          i++;
          continue;
        }
        break;
      }
      out.push({ t: 'list', ordered, start: ordered ? parseInt(first[2], 10) : 1, items });
      continue;
    }
    const buf = [line];
    i++;
    while (i < lines.length && lines[i].trim() && !blockStart(lines[i]) && !tableStart(lines, i)) buf.push(lines[i++]);
    out.push({ t: 'p', lines: buf });
  }
  return out;
}
