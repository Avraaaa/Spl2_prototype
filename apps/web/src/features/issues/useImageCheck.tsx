import { useState, type ReactNode } from 'react';
import { attachmentKind, validateAttachment } from './attachments';
import { RedactionEditor } from './RedactionEditor';

type Target = { file: File; done: (edited: File) => void };

/**
 * Routes valid images through the redaction editor before they join a pending list.
 * `add(files, original)` receives non-images and invalid files unchanged, and edited images with their original.
 */
export function useImageCheck(add: (files: File[], original?: File) => void) {
  const [queue, setQueue] = useState<Target[]>([]);
  const isCheckable = (file: File) => attachmentKind(file.name) === 'image' && validateAttachment(file) === null;

  const intercept = (files: File[]) => {
    const plain = files.filter(file => !isCheckable(file));
    if (plain.length) add(plain);
    const images = files.filter(isCheckable);
    if (images.length) {
      setQueue(current => [...current, ...images.map(file => ({ file, done: (edited: File) => add([edited], file) }))]);
    }
  };
  /** Reopen the editor on the original; `replace` receives the new edited file. */
  const editAgain = (original: File, replace: (edited: File) => void) =>
    setQueue(current => [...current, { file: original, done: replace }]);

  const current = queue[0];
  const next = () => setQueue(items => items.slice(1));
  const dialog: ReactNode = current ? (
    <RedactionEditor
      key={`${current.file.name}-${current.file.size}-${queue.length}`}
      file={current.file}
      onCancel={next}
      onDone={edited => {
        current.done(edited);
        next();
      }}
    />
  ) : null;
  return { intercept, editAgain, dialog };
}
