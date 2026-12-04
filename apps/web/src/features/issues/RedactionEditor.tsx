import { useEffect, useMemo, useRef, useState, type PointerEvent } from 'react';
import { previewRedaction, type RedactionPreview } from './attachments';
import { normaliseRect, summaryText, type Rect, sendOriginal } from './redactionGeometry';
import { drawRedacted, flattenToFile, loadImage, naturalSize, type ImageSource } from './redactionRender';
import './attachments.css';

type Tool = 'box' | 'blur';
type Edit = { tool: Tool; rect: Rect };
const MAX_DISPLAY_WIDTH = 900;
const PREVIEW_TIMEOUT_MS = 20_000;

type Props = { file: File; onDone: (edited: File) => void; onCancel: () => void };

export function RedactionEditor({ file, onDone, onCancel }: Props) {
  const [source, setSource] = useState<ImageSource | null>(null);
  const [loadError, setLoadError] = useState('');
  const [preview, setPreview] = useState<RedactionPreview | null>(null);
  const [previewFailed, setPreviewFailed] = useState(false);
  const [tool, setTool] = useState<Tool>('box');
  const [edits, setEdits] = useState<Edit[]>([]);
  const [drag, setDrag] = useState<{ x0: number; y0: number; x1: number; y1: number } | null>(null);
  const [sending, setSending] = useState(false);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const cancelRef = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    let alive = true;
    loadImage(file).then(
      image => alive && setSource(image),
      () => alive && setLoadError('This image could not be opened.'),
    );
    const controller = new AbortController();
    const timer = window.setTimeout(() => controller.abort(), PREVIEW_TIMEOUT_MS);
    previewRedaction(file, controller.signal)
      .then(
        result => alive && setPreview(result),
        () => alive && setPreviewFailed(true),
      )
      .finally(() => window.clearTimeout(timer));
    return () => {
      alive = false;
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [file]);

  useEffect(() => {
    cancelRef.current?.focus();
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') onCancel();
    };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [onCancel]);

  const natural = useMemo(() => (source ? naturalSize(source) : null), [source]);
  const autoBoxes = useMemo(() => preview?.boxes ?? [], [preview]);
  const blurs = edits.filter(edit => edit.tool === 'blur').map(edit => edit.rect);
  const manualBoxes = edits.filter(edit => edit.tool === 'box').map(edit => edit.rect);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas || !source || !natural) return;
    drawRedacted(canvas, source, natural, blurs, [...autoBoxes, ...manualBoxes], Math.min(MAX_DISPLAY_WIDTH, natural.width));
    if (drag) {
      const ctx = canvas.getContext('2d');
      const scale = canvas.width / natural.width;
      const rect = normaliseRect(drag.x0, drag.y0, drag.x1, drag.y1, natural);
      if (ctx && rect) {
        ctx.strokeStyle = tool === 'box' ? '#fff' : '#ff0';
        ctx.lineWidth = 2;
        ctx.setLineDash([6, 4]);
        ctx.strokeRect(rect.left * scale, rect.top * scale, rect.width * scale, rect.height * scale);
      }
    }
  });

  const toNatural = (event: PointerEvent<HTMLCanvasElement>) => {
    const box = event.currentTarget.getBoundingClientRect();
    const factor = (natural?.width ?? 1) / box.width;
    return { x: (event.clientX - box.left) * factor, y: (event.clientY - box.top) * factor };
  };
  const onPointerDown = (event: PointerEvent<HTMLCanvasElement>) => {
    if (!natural) return;
    event.currentTarget.setPointerCapture?.(event.pointerId);
    const { x, y } = toNatural(event);
    setDrag({ x0: x, y0: y, x1: x, y1: y });
  };
  const onPointerMove = (event: PointerEvent<HTMLCanvasElement>) => {
    if (!drag) return;
    const { x, y } = toNatural(event);
    setDrag({ ...drag, x1: x, y1: y });
  };
  const onPointerUp = () => {
    if (drag && natural) {
      const rect = normaliseRect(drag.x0, drag.y0, drag.x1, drag.y1, natural);
      if (rect) setEdits(current => [...current, { tool, rect }]);
    }
    setDrag(null);
  };

  const send = async () => {
    if (!source || !natural) return;
    setSending(true);
    try {
      // The server re-applies the automatic boxes to every frame of an unedited GIF.
      if (sendOriginal(file.name, edits.length)) onDone(file);
      else onDone(await flattenToFile(file, source, natural, blurs, [...autoBoxes, ...manualBoxes]));
    } catch {
      setLoadError('Could not prepare the image. Try again or cancel.');
      setSending(false);
    }
  };

  const checking = !preview && !previewFailed;
  return (
    <div className="image-preview-backdrop">
      <div className="redaction-editor" role="dialog" aria-modal="true" aria-labelledby="redaction-title">
        <h2 id="redaction-title">Check {file.name} before sending</h2>
        {checking && <p role="status">Checking for sensitive details…</p>}
        {preview && <p className="alert info redaction-notice" role="status">{preview.notice}</p>}
        {previewFailed && (
          <p className="alert error redaction-notice" role="status">
            Automatic check failed — cover anything sensitive yourself before sending.
          </p>
        )}
        <p className="muted">Automatic detection can miss items. Look at the whole image before sending.</p>
        <p className="muted">
          Automatic black boxes cannot be removed. Draw with a mouse or finger to cover anything else; drawing needs a pointer.
        </p>
        {file.name.toLowerCase().endsWith('.gif') && (
          <p className="muted">
            Animated GIFs keep their animation, with every frame checked by the server. Drawing on one turns it into a still image.
          </p>
        )}
        {loadError && <p className="alert error" role="alert">{loadError}</p>}
        <div className="redaction-toolbar">
          <button type="button" className="btn small" aria-pressed={tool === 'box'} onClick={() => setTool('box')}>
            Black box
          </button>
          <button type="button" className="btn small" aria-pressed={tool === 'blur'} onClick={() => setTool('blur')}>
            Blur
          </button>
          <button type="button" className="btn small ghost" disabled={edits.length === 0} onClick={() => setEdits(edits.slice(0, -1))}>
            Undo
          </button>
          <button type="button" className="btn small ghost" disabled={edits.length === 0} onClick={() => setEdits([])}>
            Clear my edits
          </button>
          <span className="muted" aria-live="polite">{summaryText(autoBoxes.length, edits.length)}</span>
        </div>
        <div className="redaction-canvas-wrap">
          <canvas
            ref={canvasRef}
            className="redaction-canvas"
            aria-label="Image to check. Draw a rectangle to cover part of it."
            onPointerDown={onPointerDown}
            onPointerMove={onPointerMove}
            onPointerUp={onPointerUp}
            onPointerCancel={() => setDrag(null)}
          />
        </div>
        <div className="redaction-actions">
          <button type="button" className="btn ghost" ref={cancelRef} onClick={onCancel}>
            Cancel
          </button>
          <button type="button" className="btn primary" disabled={!source || checking || sending} onClick={send}>
            {sending ? 'Preparing…' : 'Send this image'}
          </button>
        </div>
      </div>
    </div>
  );
}
