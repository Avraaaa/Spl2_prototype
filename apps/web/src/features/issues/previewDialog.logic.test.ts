import { describe, expect, it } from 'vitest';
import { previewErrorMessage, shouldClosePreviewOnKey } from './previewDialog.logic';

describe('preview dialog behavior', () => {
  it('maps forbidden and missing requests to the same private error', () => {
    expect(previewErrorMessage(403)).toBe('You cannot view this request');
    expect(previewErrorMessage(404)).toBe('You cannot view this request');
  });

  it('closes for Escape only', () => {
    expect(shouldClosePreviewOnKey('Escape')).toBe(true);
    expect(shouldClosePreviewOnKey('Tab')).toBe(false);
  });
});
