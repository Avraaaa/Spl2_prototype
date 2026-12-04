import { useEffect, useRef, useState } from 'react';
import './attachments.css';

export function ImagePreviewDialog({ src, name, onClose }: { src: string; name: string; onClose: () => void }) {
  const closeRef = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    closeRef.current?.focus();
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') onClose();
    };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [onClose]);
  return (
    <div className="image-preview-backdrop" onClick={onClose}>
      <div
        className="image-preview"
        role="dialog"
        aria-modal="true"
        aria-label={`Preview of ${name}`}
        onClick={event => event.stopPropagation()}
      >
        <img src={src} alt={name} />
        <p className="image-preview-caption">{name}</p>
        <button type="button" className="btn small" ref={closeRef} onClick={onClose}>
          Close
        </button>
      </div>
    </div>
  );
}

/** Thumbnail button that opens the preview and returns focus to itself on close. */
export function ThumbnailButton({ src, name }: { src: string | null; name: string }) {
  const [open, setOpen] = useState(false);
  const trigger = useRef<HTMLButtonElement>(null);
  if (!src) return null;
  const close = () => {
    setOpen(false);
    window.setTimeout(() => trigger.current?.focus(), 0);
  };
  return (
    <>
      <button
        type="button"
        ref={trigger}
        className="attachment-thumb-button"
        aria-label={`Preview ${name}`}
        onClick={() => setOpen(true)}
      >
        <img className="attachment-thumb" src={src} alt={name} loading="lazy" />
      </button>
      {open && <ImagePreviewDialog src={src} name={name} onClose={close} />}
    </>
  );
}
