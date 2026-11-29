import { describe, expect, it } from 'vitest';
import { dataToPath, percentile, scaleLinear } from './helpers';

describe('analytics chart helpers', () => {
  it('scales values into a chart range', () => {
    const scale = scaleLinear([0, 10], [100, 0]);
    expect(scale(0)).toBe(100);
    expect(scale(5)).toBe(50);
    expect(scale(10)).toBe(0);
  });

  it('calculates percentile with interpolation', () => {
    expect(percentile([1, 2, 3, 4], 0.5)).toBe(2.5);
    expect(percentile([], 0.85)).toBe(0);
  });

  it('creates SVG path data from points', () => {
    expect(dataToPath([{ x: 1, y: 2 }, { x: 4, y: 6 }])).toBe('M1,2 L4,6');
    expect(dataToPath([])).toBe('');
  });
});
