export type Point = { x: number; y: number };

export function scaleLinear(domain: [number, number], range: [number, number]) {
  const [d0, d1] = domain;
  const [r0, r1] = range;
  return (value: number) => (d0 === d1 ? (r0 + r1) / 2 : r0 + ((value - d0) / (d1 - d0)) * (r1 - r0));
}

export function percentile(values: number[], fraction: number): number {
  if (!values.length) return 0;
  const sorted = [...values].sort((a, b) => a - b);
  const position = Math.max(0, Math.min(1, fraction)) * (sorted.length - 1);
  const low = Math.floor(position);
  return (sorted[low] ?? 0) + ((sorted[Math.min(low + 1, sorted.length - 1)] ?? 0) - (sorted[low] ?? 0)) * (position - low);
}

export function dataToPath(points: Point[]): string {
  return points.map(({ x, y }, index) => `${index ? 'L' : 'M'}${x},${y}`).join(' ');
}

/** Shows the server's validation text (e.g. the 366-day cap) without the field-name prefix. */
export function filterErrorMessage(error: unknown, fallback = 'Request failed'): string {
  if (!error || typeof error !== 'object') return fallback;
  const body = error as Record<string, unknown>;
  const value = body.detail ?? body.date;
  if (typeof value === 'string') return value;
  if (Array.isArray(value) && value.length) return value.map(String).join(' ');
  const parts = Object.values(body).map((item) => (Array.isArray(item) ? item.join(' ') : String(item)));
  return parts.length ? parts.join(' · ') : fallback;
}
