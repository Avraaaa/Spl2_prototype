import { describe, expect, it } from 'vitest';
import { DOCUMENT_CHECK_FAILED, documentCheckText, isCheckableDocument } from './documentCheck';

describe('document check helper', () => {
  it('selects only valid PDF, DOCX and XLSX files', () => {
    expect(isCheckableDocument({ name: 'a.pdf', size: 10 })).toBe(true);
    expect(isCheckableDocument({ name: 'a.DOCX', size: 10 })).toBe(true);
    expect(isCheckableDocument({ name: 'a.xlsx', size: 10 })).toBe(true);
    expect(isCheckableDocument({ name: 'a.png', size: 10 })).toBe(false);
    expect(isCheckableDocument({ name: 'a.pptx', size: 10 })).toBe(false);
    expect(isCheckableDocument({ name: 'a.pdf', size: 0 })).toBe(false);
  });

  it('describes each state', () => {
    expect(documentCheckText({ state: 'pending' })).toBe('Checking…');
    expect(documentCheckText({ state: 'failed' })).toBe(DOCUMENT_CHECK_FAILED);
    expect(documentCheckText({ state: 'done', notice: 'We hid 2 items in this document — check before sending.' })).toContain(
      'hid 2',
    );
  });
});
