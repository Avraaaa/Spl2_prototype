import { attachmentServerError } from '@datasoft/shared-api';
import { readCookie } from '../../api/client';
import type { components } from '../../api/generated/schema';

/** Validation/formatting rules now live in @datasoft/shared-api (used by web and mobile) —
 * uploading itself (File/FormData) is still web-only, mobile has its own upload path. */
export {
  MAX_ATTACHMENT_SIZE,
  ATTACHMENT_ACCEPT,
  validateAttachment,
  formatFileSize,
  attachmentKind,
  attachmentServerError,
} from '@datasoft/shared-api';
export type { AttachmentKind, AttachmentCandidate } from '@datasoft/shared-api';

export async function uploadAttachment(issueId: number, file: File, commentId?: number): Promise<void> {
  const form = new FormData();
  form.append('file', file);
  if (commentId) form.append('comment', String(commentId));
  const headers = new Headers();
  const csrf = readCookie('csrftoken');
  if (csrf) headers.set('X-CSRFToken', csrf);
  const response = await fetch(`/api/issues/${issueId}/attachments/`, {
    method: 'POST',
    credentials: 'include',
    headers,
    body: form,
  });
  if (response.ok) return;
  let payload: unknown = null;
  try {
    payload = await response.json();
  } catch {
    // A proxy or server failure may return HTML; the status fallback remains useful.
  }
  throw new Error(attachmentServerError(payload, response.status));
}

export type RedactionPreview = components['schemas']['RedactionPreview'];

/** Asks the server which parts of an image it would hide. Nothing is stored. */
export async function previewRedaction(file: File, signal?: AbortSignal): Promise<RedactionPreview> {
  const form = new FormData();
  form.append('file', file);
  const headers = new Headers();
  const csrf = readCookie('csrftoken');
  if (csrf) headers.set('X-CSRFToken', csrf);
  const response = await fetch('/api/attachments/redaction-preview/', {
    method: 'POST',
    credentials: 'include',
    headers,
    body: form,
    signal,
  });
  let payload: unknown = null;
  try {
    payload = await response.json();
  } catch {
    // Non-JSON failure; the status fallback is used.
  }
  if (response.ok) return payload as RedactionPreview;
  throw new Error(attachmentServerError(payload, response.status));
}
