export type Rect = { left: number; top: number; width: number; height: number };
export type Bounds = { width: number; height: number };

export const MIN_RECT_SIZE = 4;

/** Rectangle from two drag corners (any direction), clamped to bounds; null when under 4px in either side. */
export function normaliseRect(x0: number, y0: number, x1: number, y1: number, bounds: Bounds): Rect | null {
  const clamp = (value: number, max: number) => Math.min(Math.max(value, 0), max);
  const left = clamp(Math.min(x0, x1), bounds.width);
  const right = clamp(Math.max(x0, x1), bounds.width);
  const top = clamp(Math.min(y0, y1), bounds.height);
  const bottom = clamp(Math.max(y0, y1), bounds.height);
  const width = right - left;
  const height = bottom - top;
  if (width < MIN_RECT_SIZE || height < MIN_RECT_SIZE) return null;
  return { left, top, width, height };
}

/** `scale` is displayed pixels per natural pixel. */
export function displayToNatural(rect: Rect, scale: number): Rect {
  return { left: rect.left / scale, top: rect.top / scale, width: rect.width / scale, height: rect.height / scale };
}

export function naturalToDisplay(rect: Rect, scale: number): Rect {
  return { left: rect.left * scale, top: rect.top * scale, width: rect.width * scale, height: rect.height * scale };
}

export function pixelBlockSize(width: number, height: number): number {
  return Math.max(8, Math.round(Math.min(width, height) / 10));
}

/** Same base name with the extension matching the exported type (gif becomes png). */
export function outputName(name: string, mime: string): string {
  const dot = name.lastIndexOf('.');
  const base = dot > 0 ? name.slice(0, dot) : name;
  return `${base}.${mime === 'image/jpeg' ? 'jpg' : 'png'}`;
}

/** JPEG input stays JPEG; everything else (png, gif) is exported as PNG. */
export function outputMime(name: string): 'image/png' | 'image/jpeg' {
  return /\.jpe?g$/i.test(name) ? 'image/jpeg' : 'image/png';
}

export function summaryText(auto: number, manual: number): string {
  return `${auto} automatic, ${manual} added by you`;
}

/**
 * Animated GIFs are masked frame by frame on the server. Without manual edits the
 * original file is sent so the animation survives; drawing flattens it to a still PNG.
 */
export function sendOriginal(name: string, manualEdits: number): boolean {
  return name.toLowerCase().endsWith('.gif') && manualEdits === 0;
}
