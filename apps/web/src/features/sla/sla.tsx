import { useQuery } from '@tanstack/react-query';
import { api } from '../../api/client';
import { errorMessage } from '../auth/hooks';
import './sla.css';

export type SlaTarget = { state: string; remaining_hours?: number; elapsed_hours?: number; completed?: boolean; paused?: boolean };
export type SlaSnapshot = { issue_id: number; response: SlaTarget; resolution: SlaTarget };

export function useSlaSnapshots(ids: number[]) {
  const normalized = [...new Set(ids)].sort((a, b) => a - b);
  return useQuery({
    queryKey: ['issues', 'sla', normalized],
    enabled: normalized.length > 0,
    queryFn: async () => {
      const batches: number[][] = [];
      for (let index = 0; index < normalized.length; index += 100) batches.push(normalized.slice(index, index + 100));
      const results = await Promise.all(batches.map(async batch => {
        const { data, error } = await api.GET('/api/sla/issues/', { params: { query: { ids: batch.join(',') } } });
        if (!data) throw new Error(errorMessage(error));
        return data.results as SlaSnapshot[];
      }));
      return results.flat();
    },
  });
}

function countdown(target: SlaTarget, name: string) {
  if (target.state === 'NOT_APPLICABLE') return null;
  const hours = Math.abs(target.remaining_hours ?? 0);
  const minutes = Math.max(0, Math.round(hours * 60));
  const time = `${Math.floor(minutes / 60)}h ${minutes % 60}m`;
  if (target.state === 'BREACHED') return target.completed ? `${name} breached by ${time}` : `${name} overdue by ${time}`;
  if (target.state === 'MET') return `${name} met`;
  if (target.paused) return `${name} paused · ${time} remaining`;
  return `${name} due in ${time}`;
}

export function SlaChip({ snapshot }: { snapshot?: SlaSnapshot }) {
  if (!snapshot) return null;
  const targets = [countdown(snapshot.response, 'Response'), countdown(snapshot.resolution, 'Resolution')].filter(Boolean);
  if (targets.length === 0) return null;
  const state = [snapshot.response.state, snapshot.resolution.state].find(value => value === 'BREACHED')
    ?? [snapshot.response.state, snapshot.resolution.state].find(value => value === 'AT_RISK')
    ?? ([snapshot.response.state, snapshot.resolution.state].every(value => value === 'MET' || value === 'NOT_APPLICABLE') ? 'MET' : 'ON_TRACK');
  return <span className={`sla-chip sla-${state.toLowerCase()}`} aria-label={targets.join('; ')}>{targets.join(' · ')}</span>;
}

export function SlaDashboardTile() {
  const summary = useQuery({
    queryKey: ['issues', 'sla-summary'],
    queryFn: async () => {
      const { data, error } = await api.GET('/api/sla/summary/');
      if (!data) throw new Error(errorMessage(error));
      return data as { counts: Record<string, number> };
    },
  });
  if (summary.isError) return <p className="muted">SLA summary unavailable.</p>;
  return <section className="card stack" aria-label="SLA status"><h3>SLA targets</h3><div className="stats"><strong>{summary.data?.counts.ON_TRACK ?? '—'} on track</strong><strong>{summary.data?.counts.AT_RISK ?? '—'} at risk</strong><strong>{summary.data?.counts.BREACHED ?? '—'} breached</strong></div></section>;
}
