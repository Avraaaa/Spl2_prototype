export function previewErrorMessage(status: number) {
  return status === 403 || status === 404 ? 'You cannot view this request' : null;
}

export function shouldClosePreviewOnKey(key: string) {
  return key === 'Escape';
}
