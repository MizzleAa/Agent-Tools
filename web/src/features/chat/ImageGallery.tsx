// 사내 API · MCP 도구에서 받은 이미지 — 답변 아래 썸네일 격자, 누르면 크게 보기.
// 이미지는 관리 서버가 실행 폴더에 받아 둔 파일을 주소(/api/v1/runs/{id}/images/{n}/…)로 받는다. 인증 정보는 주소에 없다.
// 받지 못한 장은 이미지 자리에 '이미지를 찾을 수 없음'과 이유를 그린다 (정상 이미지처럼 보이지 않게).
import { useState } from 'react';
import { Icon } from '@/ui/Icon';
import { ImageViewer, type ViewItem } from '@/ui/ImageViewer';
import { type ImageEntry, imageUrl } from './turnModel';

const PAGE = 12;   // 한 번에 그리는 썸네일 수 (많으면 '더 보기')
const FEW = 4;     // 이만큼까지는 크게 · 선명하게 (라벨을 그린 이미지는 격자에서도 글자가 읽히게)

export function ImageGallery({ runId, images }: { runId: string; images: ImageEntry[] }) {
  const [shown, setShown] = useState(PAGE);
  const [open, setOpen] = useState<number | null>(null);   // 볼 수 있는(viewable) 이미지 중 몇 번째
  if (!images.length) return null;
  const viewable = images.filter((im) => im.ok);
  const ok = viewable.length;
  const fromMcp = images.some((im) => im.api.startsWith('MCP '));   // 라벨을 그린 것처럼 도구가 고친 그림일 수 있다
  return (
    <div className="img-gallery">
      <div className="img-gallery-head">
        <Icon name="image" size={14} />
        <span>이미지 {images.length}장{ok < images.length ? ` · 표시 ${ok} · 실패 ${images.length - ok}` : ''}</span>
        <span className="muted small">{fromMcp ? '' : '사내 API 에서 받은 그대로 · '}누르면 크게</span>
      </div>
      <div className={`img-grid${images.length <= FEW ? ' few' : ''}`}>
        {images.slice(0, shown).map((im, i) => (
          <ImageCard key={`${im.id}-${i}`} runId={runId} image={im} index={i + 1} sharp={images.length <= FEW} onOpen={() => setOpen(viewable.indexOf(im))} />
        ))}
      </div>
      {images.length > shown && (
        <button type="button" className="btn" onClick={() => setShown((n) => n + PAGE)}>
          {Math.min(PAGE, images.length - shown)}장 더 보기 (남은 {images.length - shown}장)
        </button>
      )}
      {open !== null && viewable[open] && (
        <ImageViewer items={viewable.map((im) => viewItem(runId, im))} index={open} onIndex={setOpen} onClose={() => setOpen(null)} />
      )}
    </div>
  );
}

function ImageCard({ runId, image, index, sharp, onOpen }: { runId: string; image: ImageEntry; index: number; sharp: boolean; onOpen: () => void }) {
  const [broken, setBroken] = useState(false);
  const [size, setSize] = useState<'view' | 'thumb'>(sharp ? 'view' : 'thumb');   // 보관 기간이 지나 원본이 지워졌으면 썸네일로
  const failed = !image.ok || broken;
  const reason = !image.ok ? image.reason : '저장해 둔 이미지를 불러오지 못함';
  return (
    <figure className={`img-card${failed ? ' failed' : ''}`} title={image.path}>
      {failed ? (
        <div className="img-missing" role="img" aria-label={`이미지를 찾을 수 없음: ${image.label}`}>
          <Icon name="x" size={22} />
          <b>이미지를 찾을 수 없음</b>
          <span>{reason}</span>
        </div>
      ) : (
        <button type="button" className="img-thumb" onClick={onOpen} aria-label={`${image.label} 크게 보기`}>
          <img src={imageUrl(runId, image.id, size)} alt={image.label} loading="lazy" decoding="async"
            onError={() => (size === 'view' ? setSize('thumb') : setBroken(true))} />
        </button>
      )}
      <figcaption>
        <span className="img-n">{index}</span>
        <span className="img-label">{image.label}</span>
        {!failed && image.width > 0 && <span className="img-size">{image.width}×{image.height} · {image.format}</span>}
      </figcaption>
    </figure>
  );
}

const viewItem = (runId: string, im: ImageEntry): ViewItem => ({
  src: imageUrl(runId, im.id, 'view'), label: im.label, original: imageUrl(runId, im.id, 'original'),
  note: <>
    {im.width > 0 && <span>{im.width}×{im.height} · {im.format} · {(im.bytes / 1024).toFixed(0)}KB</span>}
    <span className="img-path">{im.api} {im.path}</span>
  </>,
});
