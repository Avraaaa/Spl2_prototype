import { describe, expect, it } from 'vitest';
import { previewRequestHref, previewLinkTarget } from './IssuePreviewDialog';

describe('request preview links', () => {
  it('routes the full request to its detail page', () => {
    expect(previewRequestHref(3359)).toBe('/issues/3359');
  });

  it('opens draft-page links in a safe new tab', () => {
    expect(previewLinkTarget(true)).toEqual({ target: '_blank', rel: 'noopener' });
    expect(previewLinkTarget(false)).toEqual({});
  });
});
