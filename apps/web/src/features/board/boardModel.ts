import { statusLabel } from '../ui/labels';
export type BoardCard = { id: number; status: string; stage: number | null };
export type BoardStage = { id: number; status: string; name: string; color?: string; is_active?: boolean };
export type StageGroup<TCard extends BoardCard> = { stage: BoardStage | null; items: TCard[] };

export function groupByStatusAndStage<TCard extends BoardCard>(
  cards: readonly TCard[],
  stages: readonly BoardStage[],
): Record<string, StageGroup<TCard>[]> {
  const statuses = [...new Set([...stages.map(stage => stage.status), ...cards.map(card => card.status)])];
  return Object.fromEntries(statuses.map(status => {
    const statusStages = stages.filter(stage => stage.status === status);
    const groups: StageGroup<TCard>[] = statusStages.map(stage => ({
      stage,
      items: cards.filter(card => card.status === status && card.stage === stage.id),
    }));
    const unassigned = cards.filter(card => card.status === status && card.stage === null);
    groups.push({ stage: null, items: unassigned });
    return [status, groups];
  }));
}

export function canDropOnStatus(from: string, to: string, allowed: readonly string[]): boolean {
  return from !== to && allowed.includes(to);
}


export function allowedStatusTargets(status: string, staff: boolean): readonly string[] {
  if (!staff) return [];
  switch (status) {
    case 'SUBMITTED': return ['ACCEPTED', 'REJECTED'];
    case 'ACCEPTED': return ['PENDING'];
    case 'PENDING': return ['IN_PROGRESS'];
    case 'IN_PROGRESS': return ['AWAITING_VERIFICATION'];
    default: return [];
  }
}

const COLUMN_ORDER = ['SUBMITTED', 'ACCEPTED', 'PENDING', 'IN_PROGRESS', 'AWAITING_VERIFICATION'] as const;

function join(labels: string[]): string {
  return labels.length <= 1 ? (labels[0] ?? '') : `${labels.slice(0, -1).join(', ')} or ${labels[labels.length - 1]}`;
}

/** A specific reason a card cannot move from one column to another, or null when the move is allowed. */
export function dropReason(from: string, to: string, staff: boolean): string | null {
  if (from === to) return null;
  if (!staff) return 'Only DataSoft staff can move requests';
  const targets = allowedStatusTargets(from, staff);
  if (targets.includes(to)) return null;
  if (from === 'AWAITING_VERIFICATION') return "Only the bank's verifier can verify a delivery";
  const fromIndex = COLUMN_ORDER.indexOf(from as (typeof COLUMN_ORDER)[number]);
  const toIndex = COLUMN_ORDER.indexOf(to as (typeof COLUMN_ORDER)[number]);
  if (fromIndex >= 0 && toIndex >= 0 && toIndex < fromIndex) return `Moving back to ${statusLabel(to)} is not allowed`;
  if (targets.length === 0) return `Requests in ${statusLabel(from)} cannot be moved from the board`;
  return `Requests in ${statusLabel(from)} can only move to ${join(targets.map(statusLabel))}`;
}

export type MoveAction = { kind: 'start' } | { kind: 'form'; workflow: 'accept' | 'reject' | 'assign' | 'deliver' };

/** Which existing workflow endpoint or form a lifecycle move uses. */
export function moveAction(from: string, to: string): MoveAction | null {
  if (!allowedStatusTargets(from, true).includes(to)) return null;
  if (from === 'PENDING' && to === 'IN_PROGRESS') return { kind: 'start' };
  switch (to) {
    case 'ACCEPTED': return { kind: 'form', workflow: 'accept' };
    case 'REJECTED': return { kind: 'form', workflow: 'reject' };
    case 'PENDING': return { kind: 'form', workflow: 'assign' };
    case 'AWAITING_VERIFICATION': return { kind: 'form', workflow: 'deliver' };
    default: return null;
  }
}
