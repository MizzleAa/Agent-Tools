// 이미지 크게 보기 — 여러 장이면 화살표(← →)로 넘긴다. 대화의 이미지 격자와 CLI 도구 결과가 같이 쓴다.
import { type ReactNode, useEffect, useState } from 'react';
import { Icon } from './Icon';
import { Modal } from './Modal';

export interface ViewItem { src: string; label: string; original?: string; note?: ReactNode }

export function ImageViewer({ items, index, onIndex, onClose }: {
  items: ViewItem[]; index: number; onIndex: (i: number) => void; onClose: () => void;
}) {
  const im = items[index];
  const many = items.length > 1;
  const go = (step: number) => onIndex((index + step + items.length) % items.length);
  useEffect(() => {
    if (!many) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'ArrowLeft') { e.preventDefault(); go(-1); } else if (e.key === 'ArrowRight') { e.preventDefault(); go(1); }
    };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  });
  return (
    <Modal onClose={onClose} wide labelledBy="img-view-title">
      <div className="sheet-head">
        <h2 className="modal-title img-view-title" id="img-view-title">{im.label}</h2>
        {many && <>
          <button type="button" className="icon-btn" aria-label="이전 이미지" title="이전 (←)" onClick={() => go(-1)}><Icon name="chevron" className="flip" /></button>
          <span className="muted small img-view-pos">{index + 1} / {items.length}</span>
          <button type="button" className="icon-btn" aria-label="다음 이미지" title="다음 (→)" onClick={() => go(1)}><Icon name="chevron" /></button>
        </>}
        {im.original && <a className="mini-btn" href={im.original} target="_blank" rel="noreferrer" title="받은 원본 그대로 (새 탭)">원본</a>}
        <button type="button" className="icon-btn" aria-label="닫기" onClick={onClose}><Icon name="x" /></button>
      </div>
      <Picture key={im.src} src={im.src} label={im.label} />
      {im.note && <div className="img-view-meta muted small">{im.note}</div>}
    </Modal>
  );
}

function Picture({ src, label }: { src: string; label: string }) {
  const [state, setState] = useState<'loading' | 'shown' | 'broken'>('loading');
  return (
    <div className="img-view">
      {state === 'broken' ? (
        <div className="img-missing"><Icon name="x" size={22} /><b>이미지를 불러오지 못함</b></div>
      ) : (
        <>
          {state === 'loading' && <span className="muted small">불러오는 중…</span>}
          <img src={src} alt={label} onLoad={() => setState('shown')} onError={() => setState('broken')}
            style={state === 'shown' ? undefined : { visibility: 'hidden' }} />
        </>
      )}
    </div>
  );
}
