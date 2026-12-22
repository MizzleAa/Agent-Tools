import { Fragment, useMemo } from 'react';
import { tokenize } from '@/features/files/highlight';
import { type Block, hasTable, type Inline, type ListItem, nestItems, parseInline, parseMarkdown } from '@/lib/markdown';
import { CopyButton } from './CopyButton';

function Inlines({ text }: { text: string }) {
  return <>{parseInline(text).map((n, i) => <InlineNode key={i} node={n} />)}</>;
}

function InlineNode({ node }: { node: Inline }) {
  switch (node.t) {
    case 'text': return <>{node.v}</>;
    case 'code': return <code className="inline">{node.v}</code>;
    case 'strong': return <strong>{node.c.map((c, i) => <InlineNode key={i} node={c} />)}</strong>;
    case 'em': return <em>{node.v}</em>;
    case 'link': return <a href={node.href} target="_blank" rel="noopener noreferrer">{node.label}</a>;
    case 'file': return <code className="inline" title={node.path}>{node.label}</code>;
  }
}

// 코드 블록 언어 이름 → features/files/highlight 의 언어 (모르는 언어는 색 없이)
const LANG_ALIAS: Record<string, string> = { py: 'python', js: 'javascript', jsx: 'javascript', ts: 'typescript', tsx: 'typescript',
  sh: 'shell', bash: 'shell', zsh: 'shell', console: 'shell', ps1: 'powershell', pwsh: 'powershell', cs: 'csharp', rs: 'rust', yml: 'yaml' };

export function CodeBlock({ code, lang }: { code: string; lang?: string }) {
  const lines = useMemo(() => tokenize(code, LANG_ALIAS[(lang ?? '').toLowerCase()] ?? (lang ?? '').toLowerCase()), [code, lang]);
  return (
    <div className="codeblock">
      <div className="codeblock-head"><span>{lang || '코드'}</span><CopyButton text={code} /></div>
      <pre><code>{lines.map((toks, i) => (
        <Fragment key={i}>{toks.map((t, j) => (t.k === 'txt' ? t.v : <span key={j} className={`t-${t.k}`}>{t.v}</span>))}{i < lines.length - 1 ? '\n' : ''}</Fragment>
      ))}</code></pre>
    </div>
  );
}

const TOTAL = /^(합계|총계|총합|소계|전체|계|total|sum)$/i;   // 합계 줄은 굵게
const LONG = /[^\s]{33,}/;                                    // 파일 이름처럼 끊을 곳 없는 긴 글자
const DATE = /^\d{4}-\d{2}-\d{2}/;                           // 날짜는 줄을 나누지 않는다
const SHORT = 14;                                             // '불량 (ng)' 처럼 짧은 칸도 나누지 않는다

/** 표 — 넓으면 표만 옆으로 밀린다. 숫자 열은 오른쪽으로 맞춰 자릿수가 줄을 서게 (맞춤은 markdown.ts 가 정한다). */
function Table({ block }: { block: Extract<Block, { t: 'table' }> }) {
  const cls = (text: string, j: number) => [block.align[j] === 'right' ? 'num' : block.align[j] === 'center' ? 'mid' : '',
    LONG.test(text) ? 'long' : '', text && (text.length <= SHORT || DATE.test(text)) ? 'whole' : ''].filter(Boolean).join(' ') || undefined;
  return (
    <div className="md-table">
      <table>
        {block.header.some(Boolean) && (
          <thead><tr>{block.header.map((c, j) => <th key={j} scope="col" className={cls('', j)}><Inlines text={c} /></th>)}</tr></thead>
        )}
        <tbody>
          {block.rows.map((r, i) => (
            <tr key={i} className={TOTAL.test(r[0].replace(/\*/g, '')) ? 'total' : undefined}>
              {r.map((c, j) => <td key={j} className={cls(c, j)}><Inlines text={c} /></td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function BlockNode({ block }: { block: Block }) {
  switch (block.t) {
    case 'code': return <CodeBlock code={block.code} lang={block.lang} />;
    case 'h': {
      const Tag = `h${Math.min(block.level + 1, 5)}` as 'h2';
      return <Tag><Inlines text={block.text} /></Tag>;
    }
    case 'hr': return <hr />;
    case 'table': return <Table block={block} />;
    case 'quote': return <blockquote>{block.blocks.map((b, i) => <BlockNode key={i} block={b} />)}</blockquote>;
    case 'list': {
      const body = (it: ListItem) => it.lines.map((l, k) => <Fragment key={k}>{k > 0 && <br />}<Inlines text={l} /></Fragment>);
      const items = nestItems(block.items).map(({ item, subs }, i) => {
        const inner = subs.map((s, j) => <li key={j}>{body(s)}</li>);
        return (
          <li key={i} className={item.sub ? 'sub' : undefined}>
            {body(item)}
            {subs.length > 0 && (subs[0].ordered ? <ol start={subs[0].num}>{inner}</ol> : <ul>{inner}</ul>)}
          </li>
        );
      });
      return block.ordered ? <ol start={block.start}>{items}</ol> : <ul>{items}</ul>;
    }
    case 'p':
      return <p>{block.lines.map((l, k) => <Fragment key={k}>{k > 0 && <br />}<Inlines text={l} /></Fragment>)}</p>;
  }
}

/** 마크다운 → 화면. 모델 출력에 HTML 이 섞여 있어도 글자로만 보인다. */
export function Markdown({ text, className = '' }: { text: string; className?: string }) {
  const blocks = useMemo(() => parseMarkdown(text), [text]);
  return <div className={`md ${className}`}>{blocks.map((b, i) => <BlockNode key={i} block={b} />)}</div>;
}

/** 도구 결과 글 — MCP 도구가 준 표는 표로, 나머지는 받은 글자 그대로 */
export function ToolText({ tool, text }: { tool: string; text: string }) {
  return tool.startsWith('mcp__') && hasTable(text) ? <Markdown className="tool-md" text={text} /> : <pre className="block">{text}</pre>;
}
