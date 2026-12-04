import { outputMime, outputName, pixelBlockSize, type Rect } from './redactionGeometry';

export type ImageSource = ImageBitmap | HTMLImageElement;

/** Draws the image with pixelated blur regions and then solid black boxes; all rects are in natural pixels. */
export function drawRedacted(
  canvas: HTMLCanvasElement,
  source: ImageSource,
  natural: { width: number; height: number },
  blurs: Rect[],
  boxes: Rect[],
  outputWidth = natural.width,
): void {
  const scale = outputWidth / natural.width;
  canvas.width = Math.max(1, Math.round(natural.width * scale));
  canvas.height = Math.max(1, Math.round(natural.height * scale));
  const ctx = canvas.getContext('2d');
  if (!ctx) throw new Error('Canvas is not supported in this browser.');
  ctx.save();
  ctx.scale(canvas.width / natural.width, canvas.height / natural.height);
  ctx.drawImage(source, 0, 0, natural.width, natural.height);
  const block = pixelBlockSize(natural.width, natural.height);
  for (const region of blurs) pixelate(ctx, source, region, block);
  ctx.fillStyle = '#000';
  for (const box of boxes) ctx.fillRect(box.left, box.top, box.width, box.height);
  ctx.restore();
}

function pixelate(ctx: CanvasRenderingContext2D, source: ImageSource, region: Rect, block: number): void {
  const small = document.createElement('canvas');
  small.width = Math.max(1, Math.ceil(region.width / block));
  small.height = Math.max(1, Math.ceil(region.height / block));
  const smallCtx = small.getContext('2d');
  if (!smallCtx) return;
  smallCtx.drawImage(source, region.left, region.top, region.width, region.height, 0, 0, small.width, small.height);
  ctx.save();
  ctx.beginPath();
  ctx.rect(region.left, region.top, region.width, region.height);
  ctx.clip();
  ctx.imageSmoothingEnabled = false;
  ctx.drawImage(small, 0, 0, small.width, small.height, region.left, region.top, small.width * block, small.height * block);
  ctx.restore();
}

/** Flattens all edits into a new File at natural size (PNG, or JPEG for jpg input). */
export async function flattenToFile(
  file: File,
  source: ImageSource,
  natural: { width: number; height: number },
  blurs: Rect[],
  boxes: Rect[],
): Promise<File> {
  const canvas = document.createElement('canvas');
  drawRedacted(canvas, source, natural, blurs, boxes);
  const mime = outputMime(file.name);
  const blob = await new Promise<Blob | null>(resolve => canvas.toBlob(resolve, mime, mime === 'image/jpeg' ? 0.92 : undefined));
  if (!blob) throw new Error('Could not prepare the image.');
  return new File([blob], outputName(file.name, mime), { type: mime, lastModified: Date.now() });
}

export async function loadImage(file: File): Promise<ImageSource> {
  if (typeof createImageBitmap === 'function') {
    return createImageBitmap(file, { imageOrientation: 'from-image' });
  }
  const url = URL.createObjectURL(file);
  try {
    const image = new Image();
    image.src = url;
    await image.decode();
    return image;
  } finally {
    URL.revokeObjectURL(url);
  }
}

export function naturalSize(source: ImageSource): { width: number; height: number } {
  return 'naturalWidth' in source
    ? { width: source.naturalWidth, height: source.naturalHeight }
    : { width: source.width, height: source.height };
}
