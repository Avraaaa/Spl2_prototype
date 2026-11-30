import { describe, expect, it } from 'vitest';
import { filterErrorMessage } from './helpers';

describe('analytics filter error messages', () => {
  it('shows the server date-range message without a field prefix', () => {
    expect(filterErrorMessage({ date: 'Date range cannot exceed 366 days.' })).toBe('Date range cannot exceed 366 days.');
    expect(filterErrorMessage({ date: ['Date range cannot exceed 366 days.'] })).toBe('Date range cannot exceed 366 days.');
  });

  it('handles detail, other fields and unknown errors', () => {
    expect(filterErrorMessage({ detail: 'Not allowed.' })).toBe('Not allowed.');
    expect(filterErrorMessage({ bank: ['Use a positive integer.'] })).toBe('Use a positive integer.');
    expect(filterErrorMessage(undefined)).toBe('Request failed');
  });
});
