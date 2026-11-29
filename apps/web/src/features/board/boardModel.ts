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