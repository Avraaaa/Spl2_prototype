export type ClipboardItemLike = {
  kind: string;
  type: string;
  getAsFile(): File | null;
};

const EXTENSIONS: Record<string, string> = {
  'image/png': 'png',
  'image/jpeg': 'jpg',
  'image/gif': 'gif',
};

const pad = (value: number) => String(value).padStart(2, '0');

function stamp(now: Date): string {
  const date = `${now.getFullYear()}${pad(now.getMonth() + 1)}${pad(now.getDate())}`;
  return `${date}-${pad(now.getHours())}${pad(now.getMinutes())}${pad(now.getSeconds())}`;
}

export function screenshotMarker(n: number): string {
  return `[Screenshot ${n}]`;
}

/** Extracts pasted PNG/JPEG/GIF files, renamed screenshot-YYYYMMDD-HHMMSS-<n>.<ext>. */
export function imageFilesFromClipboard(
  items: ArrayLike<ClipboardItemLike>,
  now: Date,
  startIndex: number,
): File[] {
  const files: File[] = [];
  for (let i = 0; i < items.length; i += 1) {
    const item = items[i];
    const extension = item ? EXTENSIONS[item.type] : undefined;
    if (!item || item.kind !== 'file' || !extension) continue;
    const blob = item.getAsFile();
    if (!blob) continue;
    const name = `screenshot-${stamp(now)}-${startIndex + files.length}.${extension}`;
    files.push(new File([blob], name, { type: item.type }));
  }
  return files;
}

/** Replaces the selection with a marker, separated from neighbouring text by a space. */
export function insertMarker(
  text: string,
  selectionStart: number,
  selectionEnd: number,
  marker: string,
): { text: string; caret: number } {
  const start = Math.max(0, Math.min(selectionStart, text.length));
  const end = Math.max(start, Math.min(selectionEnd, text.length));
  const before = text.slice(0, start);
  const after = text.slice(end);
  const lead = before === '' || /\s$/.test(before) ? '' : ' ';
  const trail = after === '' || /^\s/.test(after) ? '' : ' ';
  const inserted = `${lead}${marker}${trail}`;
  return { text: `${before}${inserted}${after}`, caret: before.length + lead.length + marker.length + trail.length };
}
