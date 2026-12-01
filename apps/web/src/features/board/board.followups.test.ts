import { describe, expect, it } from 'vitest';
import { allowedStatusTargets, dropReason, moveAction } from './boardModel';

describe('board drop reasons', () => {
  it('returns null for allowed moves and for staying in the same column', () => {
    expect(dropReason('SUBMITTED', 'ACCEPTED', true)).toBeNull();
    expect(dropReason('SUBMITTED', 'REJECTED', true)).toBeNull();
    expect(dropReason('PENDING', 'IN_PROGRESS', true)).toBeNull();
    expect(dropReason('PENDING', 'PENDING', true)).toBeNull();
  });

  it('explains why a submitted request cannot skip ahead', () => {
    expect(dropReason('SUBMITTED', 'PENDING', true)).toBe('Requests in Submitted can only move to Accepted or Rejected');
  });

  it('explains that backward moves are not allowed', () => {
    expect(dropReason('ACCEPTED', 'SUBMITTED', true)).toBe('Moving back to Submitted is not allowed');
    expect(dropReason('IN_PROGRESS', 'PENDING', true)).toBe('Moving back to Pending is not allowed');
  });

  it('says only the bank verifier can verify a delivery', () => {
    expect(dropReason('AWAITING_VERIFICATION', 'IN_PROGRESS', true)).toBe("Only the bank's verifier can verify a delivery");
  });

  it('explains non-staff and skipped-step cases', () => {
    expect(dropReason('SUBMITTED', 'ACCEPTED', false)).toBe('Only DataSoft staff can move requests');
    expect(dropReason('ACCEPTED', 'IN_PROGRESS', true)).toBe('Requests in Accepted can only move to Pending');
  });

  it('agrees with allowedStatusTargets for every column pair', () => {
    const columns = ['SUBMITTED', 'ACCEPTED', 'PENDING', 'IN_PROGRESS', 'AWAITING_VERIFICATION'];
    for (const from of columns) for (const to of columns) {
      if (from === to) continue;
      expect(dropReason(from, to, true) === null).toBe(allowedStatusTargets(from, true).includes(to));
    }
  });
});

describe('board move mapping', () => {
  it('maps lifecycle moves to the existing form or endpoint', () => {
    expect(moveAction('SUBMITTED', 'ACCEPTED')).toEqual({ kind: 'form', workflow: 'accept' });
    expect(moveAction('SUBMITTED', 'REJECTED')).toEqual({ kind: 'form', workflow: 'reject' });
    expect(moveAction('ACCEPTED', 'PENDING')).toEqual({ kind: 'form', workflow: 'assign' });
    expect(moveAction('PENDING', 'IN_PROGRESS')).toEqual({ kind: 'start' });
    expect(moveAction('IN_PROGRESS', 'AWAITING_VERIFICATION')).toEqual({ kind: 'form', workflow: 'deliver' });
  });

  it('returns null for moves the workflow does not allow', () => {
    expect(moveAction('SUBMITTED', 'IN_PROGRESS')).toBeNull();
    expect(moveAction('AWAITING_VERIFICATION', 'CLOSED')).toBeNull();
    expect(moveAction('PENDING', 'PENDING')).toBeNull();
  });
});
