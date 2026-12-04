import { useEffect, useState } from 'react';
import { previewRedaction } from './attachments';
import { documentCheckText, isCheckableDocument, type DocumentCheckState } from './documentCheck';

const CHECK_TIMEOUT_MS = 20_000;

/** Shows what the server would hide in a pending PDF, DOCX or XLSX. Nothing is stored. */
export function DocumentCheckNotice({ file }: { file: File }) {
  const [result, setResult] = useState<{ file: File; check: DocumentCheckState } | null>(null);
  const checkable = isCheckableDocument(file);
  useEffect(() => {
    if (!checkable) return;
    let active = true;
    const controller = new AbortController();
    const timer = window.setTimeout(() => controller.abort(), CHECK_TIMEOUT_MS);
    previewRedaction(file, controller.signal)
      .then(preview => active && setResult({ file, check: { state: 'done', notice: preview.notice } }))
      .catch(() => active && setResult({ file, check: { state: 'failed' } }))
      .finally(() => window.clearTimeout(timer));
    return () => {
      active = false;
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [file, checkable]);
  if (!checkable) return null;
  const check: DocumentCheckState = result?.file === file ? result.check : { state: 'pending' };
  return (
    <span className={`document-check ${check.state}`} role="status">
      {documentCheckText(check)}
    </span>
  );
}
