import { describe, expect, it } from 'vitest';
import { sendOriginal } from './redactionGeometry';

describe('sendOriginal', () => {
  it('keeps an unedited GIF so its animation survives', () => {
    expect(sendOriginal('loop.GIF', 0)).toBe(true);
  });
  it('flattens a GIF once the officer draws on it, and never keeps other types', () => {
    expect(sendOriginal('loop.gif', 1)).toBe(false);
    expect(sendOriginal('shot.png', 0)).toBe(false);
    expect(sendOriginal('photo.jpg', 0)).toBe(false);
  });
});
