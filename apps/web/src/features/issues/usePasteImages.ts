import { useRef, type ClipboardEvent } from 'react';
import { imageFilesFromClipboard, insertMarker, screenshotMarker } from './pasteImages';
import { validateAttachment } from './attachments';

/**
 * Paste handler for a textarea: image files go to `addFiles` (which shows the usual
 * validation errors) and valid ones leave "[Screenshot n]" markers at the caret.
 */
export function usePasteImages(getText: () => string, setText: (value: string) => void, addFiles: (files: File[]) => void) {
  const counter = useRef(0);
  return (event: ClipboardEvent<HTMLTextAreaElement>) => {
    const files = imageFilesFromClipboard(event.clipboardData?.items ?? [], new Date(), counter.current + 1);
    if (files.length === 0) return;
    event.preventDefault();
    addFiles(files);
    const valid = files.filter(file => validateAttachment(file) === null);
    if (valid.length === 0) return;
    const markers = valid.map(() => {
      counter.current += 1;
      return screenshotMarker(counter.current);
    });
    const target = event.currentTarget;
    const result = insertMarker(getText(), target.selectionStart, target.selectionEnd, markers.join(' '));
    setText(result.text);
    window.requestAnimationFrame(() => target.setSelectionRange(result.caret, result.caret));
  };
}
