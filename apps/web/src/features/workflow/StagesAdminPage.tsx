import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import type { components } from '../../api/generated/schema';
import { api } from '../../api/client';
import { errorMessage } from '../auth/hooks';
import { PageHeader } from '../ui/PageHeader';
import { ColorChip } from '../ui/ColorChip';

type Stage = components['schemas']['IssueStage'];
type StageBody = components['schemas']['IssueStageRequest'];
const STAGE_STATUSES = ['DRAFT', 'SUBMITTED', 'ACCEPTED', 'REJECTED', 'PENDING', 'IN_PROGRESS', 'AWAITING_VERIFICATION', 'VERIFIED', 'CLOSED'] as const satisfies readonly StageBody['status'][];

export function StagesAdminPage() {
  const qc = useQueryClient();
  const [status, setStatus] = useState<StageBody['status']>('SUBMITTED');
  const [name, setName] = useState('');
  const [color, setColor] = useState('#64748B');
  const stages = useQuery({
    queryKey: ['workflow-stages'],
    queryFn: async () => {
      const { data, error } = await api.GET('/api/workflow/stages/');
      if (!data) throw new Error(errorMessage(error));
      return data;
    },
  });
  const save = useMutation({
    mutationFn: async (input: { id: number; body: Partial<StageBody> } | { id?: undefined; body: StageBody }) => {
      const result = input.id === undefined
        ? await api.POST('/api/workflow/stages/', { body: input.body })
        : await api.PATCH('/api/workflow/stages/{stage_id}/', {
          params: { path: { stage_id: input.id } },
          body: input.body,
        });
      if (!result.data) throw new Error(errorMessage(result.error));
      return result.data;
    },
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['workflow-stages'] }); qc.invalidateQueries({ queryKey: ['request-board'] }); },
  });
  const create = () => {
    if (!name.trim()) return;
    save.mutate({ body: { status, name: name.trim(), color, position: (stages.data ?? []).filter(stage => stage.status === status).length, is_active: true } });
    setName('');
  };
  const update = (stage: Stage, changes: Partial<StageBody>) => save.mutate({ id: stage.id, body: changes });
  const ordered = [...(stages.data ?? [])].sort((a, b) => a.status.localeCompare(b.status) || (a.position ?? 0) - (b.position ?? 0) || a.id - b.id);
  return (
    <section className="stack">
      <PageHeader title="Workflow stages" subtitle="Add staff-only sub-stages within the fixed request lifecycle." />
      {stages.isError && <p className="alert error" role="alert">{stages.error.message}</p>}
      {save.isError && <p className="alert error" role="alert">{save.error.message}</p>}
      <form className="card toolbar" onSubmit={event => { event.preventDefault(); create(); }}>
        <label>Status<select value={status} onChange={event => setStatus(STAGE_STATUSES.find(item => item === event.target.value) ?? status)}>{STAGE_STATUSES.map(item => <option key={item} value={item}>{item.replaceAll('_', ' ').toLowerCase()}</option>)}</select></label>
        <label>Stage name<input value={name} maxLength={80} onChange={event => setName(event.target.value)} required /></label>
        <label>Colour<input type="color" value={color} onChange={event => setColor(event.target.value)} /></label>
        <ColorChip color={color}>{name || 'Stage preview'}</ColorChip>
        <button className="btn primary" type="submit" disabled={save.isPending || !name.trim()}>Add stage</button>
      </form>
      {STAGE_STATUSES.map(group => <section className="card stack" key={group}>
        <h2>{group.replaceAll('_', ' ').toLowerCase()}</h2>
        {ordered.filter(stage => stage.status === group).map((stage, index, groupStages) => (
          <StageRow
            key={stage.id}
            stage={stage}
            pending={save.isPending}
            index={index}
            isFirst={index === 0}
            isLast={index === groupStages.length - 1}
            onSave={changes => update(stage, changes)}
          />
        ))}
        {ordered.every(stage => stage.status !== group) && <p className="muted">No stages configured.</p>}
      </section>)}
    </section>
  );
}

function StageRow({ stage, pending, index, isFirst, isLast, onSave }: {
  stage: Stage;
  pending: boolean;
  index: number;
  isFirst: boolean;
  isLast: boolean;
  onSave: (changes: Partial<StageBody>) => void;
}) {
  const [name, setName] = useState(stage.name);
  const [color, setColor] = useState(stage.color ?? '#64748B');
  return <div className="stage-admin-row">
    <input aria-label={`${stage.name} name`} value={name} maxLength={80} onChange={event => setName(event.target.value)} disabled={pending || stage.is_active === false} />
    <input aria-label={`${stage.name} colour`} type="color" value={color} onChange={event => setColor(event.target.value)} disabled={pending || stage.is_active === false} />
    <ColorChip color={color}>{name}</ColorChip>
    <button className="btn small" disabled={pending || !name.trim() || (name === stage.name && color === stage.color)} onClick={() => onSave({ name: name.trim(), color })}>Save</button>
    <button
      className="btn small"
      aria-label={`Move ${stage.name} up`}
      disabled={pending || isFirst}
      onClick={() => onSave({ position: Math.max(0, index - 1) })}
    >↑</button>
    <button
      className="btn small"
      aria-label={`Move ${stage.name} down`}
      disabled={pending || isLast}
      onClick={() => onSave({ position: index + 1 })}
    >↓</button>
    <button className="btn small" disabled={pending} onClick={() => onSave({ is_active: stage.is_active === false })}>{stage.is_active !== false ? 'Deactivate' : 'Reactivate'}</button>
  </div>;
}
