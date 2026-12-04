import { describe, expect, it } from 'vitest';
import { imageFilesFromClipboard, insertMarker, screenshotMarker } from './pasteImages';

const item = (kind: string, type: string, name = 'x') => ({
  kind,
  type,
  getAsFile: () => new File(['data'], name, { type }),
});
const now = new Date(2026, 0, 5, 9, 7, 3);

describe('imageFilesFromClipboard', () => {
  it('renames pasted images with timestamp, index and extension', () => {
    const files = imageFilesFromClipboard([item('file', 'image/png'), item('file', 'image/jpeg'), item('file', 'image/gif')], now, 2);
    expect(files.map(f => f.name)).toEqual([
      'screenshot-20260105-090703-2.png',
      'screenshot-20260105-090703-3.jpg',
      'screenshot-20260105-090703-4.gif',
    ]);
    expect(files[0]?.type).toBe('image/png');
  });
  it('ignores strings and non-image or unsupported files', () => {
    const files = imageFilesFromClipboard(
      [item('string', 'image/png'), item('file', 'application/pdf'), item('file', 'image/webp'), item('file', 'image/png')],
      now,
      1,
    );
    expect(files.map(f => f.name)).toEqual(['screenshot-20260105-090703-1.png']);
  });
  it('returns nothing for text-only clipboards', () => {
    expect(imageFilesFromClipboard([item('string', 'text/plain')], now, 1)).toEqual([]);
  });
});

describe('insertMarker', () => {
  it('inserts into empty text', () => {
    expect(insertMarker('', 0, 0, '[Screenshot 1]')).toEqual({ text: '[Screenshot 1]', caret: 14 });
  });
  it('separates from surrounding words', () => {
    const r = insertMarker('seeabove', 3, 3, '[Screenshot 1]');
    expect(r.text).toBe('see [Screenshot 1] above');
    expect(r.caret).toBe('see [Screenshot 1] '.length);
  });
  it('replaces a selection', () => {
    const r = insertMarker('a XXX b', 2, 5, '[Screenshot 2]');
    expect(r.text).toBe('a [Screenshot 2] b');
    expect(r.caret).toBe(16);
  });
  it('does not add spaces next to newlines', () => {
    expect(insertMarker('a\n', 2, 2, '[M]').text).toBe('a\n[M]');
  });
});

describe('numbering', () => {
  it('continues across pastes', () => {
    const first = imageFilesFromClipboard([item('file', 'image/png')], now, 1);
    const second = imageFilesFromClipboard([item('file', 'image/png')], now, first.length + 1);
    expect(second[0]?.name.endsWith('-2.png')).toBe(true);
    expect(screenshotMarker(2)).toBe('[Screenshot 2]');
  });
});
