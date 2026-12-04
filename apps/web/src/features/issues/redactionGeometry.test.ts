import { describe, expect, it } from 'vitest';
import {
  displayToNatural,
  naturalToDisplay,
  normaliseRect,
  outputMime,
  outputName,
  pixelBlockSize,
  summaryText,
} from './redactionGeometry';

const bounds = { width: 100, height: 80 };

describe('normaliseRect', () => {
  it('handles any drag direction', () => {
    const expected = { left: 10, top: 20, width: 30, height: 40 };
    expect(normaliseRect(10, 20, 40, 60, bounds)).toEqual(expected);
    expect(normaliseRect(40, 60, 10, 20, bounds)).toEqual(expected);
    expect(normaliseRect(40, 20, 10, 60, bounds)).toEqual(expected);
  });
  it('clamps to the image bounds', () => {
    expect(normaliseRect(-20, -5, 500, 500, bounds)).toEqual({ left: 0, top: 0, width: 100, height: 80 });
  });
  it('drops rectangles under 4px', () => {
    expect(normaliseRect(10, 10, 13, 50, bounds)).toBeNull();
    expect(normaliseRect(10, 10, 50, 13, bounds)).toBeNull();
    expect(normaliseRect(10, 10, 14, 14, bounds)).not.toBeNull();
    expect(normaliseRect(200, 10, 300, 50, bounds)).toBeNull();
  });
});

describe('coordinate conversion', () => {
  it('round-trips between display and natural space', () => {
    const rect = { left: 10, top: 20, width: 30, height: 40 };
    expect(displayToNatural(rect, 0.5)).toEqual({ left: 20, top: 40, width: 60, height: 80 });
    expect(naturalToDisplay(displayToNatural(rect, 0.4), 0.4).width).toBeCloseTo(30);
  });
});

describe('pixelBlockSize', () => {
  it('has a floor of 8 and scales with the smaller side', () => {
    expect(pixelBlockSize(40, 30)).toBe(8);
    expect(pixelBlockSize(1000, 600)).toBe(60);
    expect(pixelBlockSize(2000, 3000)).toBe(200);
  });
});

describe('outputName and outputMime', () => {
  it('maps extensions to the exported type', () => {
    expect(outputName('shot.gif', 'image/png')).toBe('shot.png');
    expect(outputName('a.b.PNG', 'image/png')).toBe('a.b.png');
    expect(outputName('photo.jpeg', 'image/jpeg')).toBe('photo.jpg');
    expect(outputName('noext', 'image/png')).toBe('noext.png');
    expect(outputMime('x.JPG')).toBe('image/jpeg');
    expect(outputMime('x.jpeg')).toBe('image/jpeg');
    expect(outputMime('x.gif')).toBe('image/png');
  });
});

describe('summaryText', () => {
  it('reports both counts', () => {
    expect(summaryText(3, 1)).toBe('3 automatic, 1 added by you');
  });
});
