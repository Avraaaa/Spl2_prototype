import { attachmentKind, validateAttachment } from './attachments';

export type DocumentCheckState =
  | { state: 'pending' }
  | { state: 'done'; notice: string }
  | { state: 'failed' };

export const DOCUMENT_CHECK_FAILED =
  'Automatic check failed — the server will still mask the document on upload.';
export const DOCUMENT_CHECKING = 'Checking…';

/** PDF, DOCX and XLSX files are masked on the server and get a preview notice. */
export function isCheckableDocument(file: { name: string; size: number }): boolean {
  return ['pdf', 'document', 'sheet'].includes(attachmentKind(file.name)) && validateAttachment(file) === null;
}

export function documentCheckText(check: DocumentCheckState): string {
  if (check.state === 'pending') return DOCUMENT_CHECKING;
  if (check.state === 'failed') return DOCUMENT_CHECK_FAILED;
  return check.notice;
}
