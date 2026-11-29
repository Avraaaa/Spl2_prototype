import { describe, expect, it } from 'vitest';
import { allowedStatusTargets, groupByStatusAndStage, canDropOnStatus } from './boardModel';

const items = [
  { id: 1, status: 'SUBMITTED', stage: 2 },
  { id: 2, status: 'SUBMITTED', stage: null },
  { id: 3, status: 'PENDING', stage: 3 },
];

describe('request board helpers', () => {
  it('groups cards under their status and stage, with an unassigned group', () => {
    const grouped = groupByStatusAndStage(items, [
      { id: 2, status: 'SUBMITTED', name: 'Triage', color: '#112233' },
      { id: 3, status: 'PENDING', name: 'Ready', color: '#223344' },
    ]);
    expect(grouped.SUBMITTED?.map(group => [group.stage?.name ?? null, group.items.map(item => item.id)])).toEqual([
      ['Triage', [1]],
      [null, [2]],
    ]);
    expect(grouped.PENDING?.[0]?.items.map(item => item.id)).toEqual([3]);
    expect(grouped.PENDING?.[1]).toEqual({ stage: null, items: [] });
  });

  it('permits only server-declared staff lifecycle destinations', () => {
    expect(allowedStatusTargets('SUBMITTED', true)).toEqual(['ACCEPTED', 'REJECTED']);
    expect(canDropOnStatus('ACCEPTED', 'PENDING', allowedStatusTargets('ACCEPTED', true))).toBe(true);
    expect(canDropOnStatus('SUBMITTED', 'ACCEPTED', allowedStatusTargets('SUBMITTED', false))).toBe(false);
    expect(canDropOnStatus('SUBMITTED', 'CLOSED', ['PENDING'])).toBe(false);
    expect(canDropOnStatus('SUBMITTED', 'SUBMITTED', ['PENDING'])).toBe(false);
  });
});
