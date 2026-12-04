import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import type { components } from '../../api/generated/schema';
import { api } from '../../api/client';
import { errorMessage } from '../auth/hooks';
import type { PortalUser } from '../auth/roles';
import { isStaff } from '../auth/nav';
import { useBanks } from '../issues/hooks';
import { ColorChip } from '../ui/ColorChip';
import { useDisplayColors } from '../ui/useDisplayColors';
import { priorityLabel, statusLabel, typeLabel } from '../ui/labels';
import { PageHeader } from '../ui/PageHeader';
import { allowedStatusTargets, dropReason, groupByStatusAndStage, moveAction } from './boardModel';
import './board.css';
import { SlaChip, useSlaSnapshots } from '../sla/sla';

type BoardData = components['schemas']['IssueBoard'];
type BoardIssue = components['schemas']['BoardIssue'];
type SlaBoardIssue = BoardIssue & { sla?: import('../sla/sla').SlaSnapshot };
type Stage = components['schemas']['IssueStage'];
type BoardFilters = { organization: string; assignee: string; priority: string; request_type: string; label: string };

const COLUMNS = ['SUBMITTED', 'ACCEPTED', 'PENDING', 'IN_PROGRESS', 'AWAITING_VERIFICATION'];

function Card({ issue, stages, colors, onStage, onStatus, onDragStart, onDragEnd }: {
  issue: SlaBoardIssue;
  stages: Stage[];
  colors: ReturnType<typeof useDisplayColors>['data'];
  onStage: (issue: BoardIssue, stage: number | null) => void;
  onStatus: (issue: BoardIssue, status: string) => void;
  onDragStart: (issue: BoardIssue) => void;
  onDragEnd: () => void;
}) {
  return (
    <article className="card board-request" draggable onDragEnd={onDragEnd} onDragStart={event => {
      event.dataTransfer.setData('text/plain', String(issue.id));
      event.dataTransfer.effectAllowed = 'move';
      onDragStart(issue);
    }}>
      <div className="board-card-title"><Link to={`/issues/${issue.id}`}>{issue.reference ?? `Request ${issue.id}`}</Link><strong>{issue.title || 'Untitled request'}</strong></div>
      <div className="board-card-meta">
        <ColorChip>{issue.organization_name}</ColorChip>
        <ColorChip color={issue.request_type ? colors?.request_types[issue.request_type] : undefined}>{typeLabel(issue.request_type)}</ColorChip>
        {issue.confirmed_label && <ColorChip color={colors?.labels[issue.confirmed_label.name]}>{issue.confirmed_label.name}</ColorChip>}
        <span>{priorityLabel(issue.priority)}</span>
        <span>{issue.assignee_name ?? 'Unassigned'}</span>
      </div>
      <SlaChip snapshot={issue.sla} />
      <label className="board-keyboard-move">
        Move request
        <select aria-label={`Move ${issue.reference ?? issue.id}`} value="" onChange={event => {
          const [kind, value] = event.target.value.split(':');
          if (kind === 'stage') onStage(issue, value === 'none' ? null : Number(value));
          if (kind === 'status' && value) onStatus(issue, value);
          event.target.value = '';
        }}>
          <option value="">Choose stage or status</option>
          <option value="stage:none">Unstaged</option>
          {stages.filter(stage => stage.status === issue.status && stage.is_active !== false).map(stage => <option key={stage.id} value={`stage:${stage.id}`}>{stage.name}</option>)}
          {allowedStatusTargets(issue.status, true).map(status => (
            <option key={status} value={`status:${status}`}>{statusLabel(status)}</option>
          ))}
        </select>
      </label>
    </article>
  );
}

export function RequestBoardPage({ me }: { me: PortalUser }) {
  const staff = isStaff(me);
  const navigate = useNavigate();
  const qc = useQueryClient();
  const colors = useDisplayColors();
  const banks = useBanks(staff);
  const assignees = useQuery({
    queryKey: ['workflow', 'assignees'],
    enabled: staff,
    queryFn: async () => {
      const { data, error } = await api.GET('/api/issues/assignees/');
      if (!data) throw new Error(errorMessage(error));
      return data;
    },
  });
  const [filters, setFilters] = useState<BoardFilters>({ organization: '', assignee: '', priority: '', request_type: '', label: '' });
  const [notice, setNotice] = useState('');
  const [draggedId, setDraggedId] = useState<number | null>(null);
  const queryKey = ['request-board', filters] as const;
  const board = useQuery({
    queryKey,
    enabled: staff,
    queryFn: async () => {
      const { data, error } = await api.GET('/api/issues/board/', { params: { query: {
        organization: filters.organization ? Number(filters.organization) : undefined,
        assignee: filters.assignee || undefined,
        priority: filters.priority || undefined,
        request_type: filters.request_type || undefined,
        label: filters.label ? Number(filters.label) : undefined,
      } } });
      if (!data) throw new Error(errorMessage(error));
      return data;
    },
  });
  const moveStage = useMutation({
    mutationFn: async ({ issue, stage }: { issue: BoardIssue; stage: number | null }) => {
      if (issue.version === undefined) throw new Error('Request version is unavailable. Reload the board.');
      const { data, error, response } = await api.POST('/api/issues/{issue_id}/stage/', {
        params: { path: { issue_id: issue.id } },
        body: { stage, version: issue.version },
      });
      if (response.status === 409) throw new Error('This request changed. Reload the board and try again.');
      if (!data) throw new Error(errorMessage(error));
      return { issue, stage };
    },
    onMutate: async ({ issue, stage }) => {
      await qc.cancelQueries({ queryKey });
      const previous = qc.getQueryData<BoardData>(queryKey);
      if (previous) {
        const selected = previous.stages.find(item => item.id === stage);
        qc.setQueryData<BoardData>(queryKey, { ...previous, issues: previous.issues.map(card => card.id === issue.id ? { ...card, stage, stage_name: selected?.name ?? null, stage_color: selected?.color ?? null } : card) });
      }
      return { previous };
    },
    onError: (_error, _variables, context) => { if (context?.previous) qc.setQueryData(queryKey, context.previous); },
    onSettled: () => { qc.invalidateQueries({ queryKey: ['request-board'] }); qc.invalidateQueries({ queryKey: ['issues'] }); },
  });
  const startWork = useMutation({
    mutationFn: async (issue: BoardIssue) => {
      if (issue.version === undefined) throw new Error('Request version is unavailable. Reload the board.');
      const { data, error, response } = await api.POST('/api/issues/{id}/start/', {
        params: { path: { id: issue.id } },
        body: { version: issue.version },
      });
      if (response.status === 409) throw new Error('This request changed. Reload the board and try again.');
      if (!data) throw new Error(errorMessage(error));
      return issue.id;
    },
    onMutate: async (issue) => {
      await qc.cancelQueries({ queryKey });
      const previous = qc.getQueryData<BoardData>(queryKey);
      if (previous) {
        qc.setQueryData<BoardData>(queryKey, {
          ...previous,
          issues: previous.issues.map((card) => card.id === issue.id
            ? { ...card, status: 'IN_PROGRESS', stage: null, stage_name: null, stage_color: null }
            : card),
        });
      }
      return { previous };
    },
    onError: (error, _issue, context) => {
      if (context?.previous) qc.setQueryData(queryKey, context.previous);
      setNotice(error.message);
    },
    onSettled: () => {
      qc.invalidateQueries({ queryKey: ['request-board'] });
      qc.invalidateQueries({ queryKey: ['issues'] });
    },
  });
  const stages = board.data?.stages ?? [];
  const issues = board.data?.issues ?? [];
  const sla = useSlaSnapshots(issues.map(issue => issue.id));
  const slaByIssue = new Map((sla.data ?? []).map(item => [item.issue_id, item]));
  const groups = groupByStatusAndStage(issues, stages);
  const transition = (issue: BoardIssue, status: string) => {
    if (moveStage.isPending || startWork.isPending) return;
    if (dropReason(issue.status, status, staff) !== null) return;
    const action = moveAction(issue.status, status);
    if (action?.kind === 'start') {
      startWork.mutate(issue);
    } else if (action?.kind === 'form') {
      navigate(`/issues/${issue.id}?workflow=${action.workflow}`);
    }
  };
  const stageMove = (issue: BoardIssue, stage: number | null) => {
    if (moveStage.isPending || startWork.isPending || issue.stage === stage) return;
    if (stage !== null && !stages.some(item => item.id === stage && item.status === issue.status && item.is_active !== false)) return;
    moveStage.mutate({ issue, stage });
  };
  if (!staff) return <section className="stack"><PageHeader title="Request board" /><p className="alert error">The request board is available to DataSoft staff.</p></section>;
  return (
    <section className="stack">
      <PageHeader title="Request board" subtitle="Organize staff requests by lifecycle status and custom sub-stage." />
      {notice && <p className="alert info" role="status">{notice}<button type="button" className="btn small" onClick={() => setNotice('')}>Dismiss</button></p>}
      {board.data?.truncated && <p role="status">Showing the first 500 requests. Narrow the filters to see more results.</p>}
      {board.isError && <p className="alert error" role="alert">{board.error.message}</p>}
      {moveStage.isError && <p className="alert error" role="alert">{moveStage.error.message}</p>}
      <div className="card toolbar">
        <select aria-label="Bank filter" value={filters.organization} onChange={e => setFilters(old => ({ ...old, organization: e.target.value }))}><option value="">All banks</option>{(banks.data ?? []).map(bank => <option key={bank.id} value={bank.id}>{bank.name}</option>)}</select>
        <select aria-label="Assignee filter" value={filters.assignee} onChange={e => setFilters(old => ({ ...old, assignee: e.target.value }))}><option value="">All assignees</option><option value="me">Assigned to me</option>{assignees.data?.map((assignee) => <option key={assignee.id} value={assignee.id}>{assignee.full_name}</option>)}</select>
        <select aria-label="Priority filter" value={filters.priority} onChange={e => setFilters(old => ({ ...old, priority: e.target.value }))}><option value="">All priorities</option>{['LOW', 'MEDIUM', 'HIGH', 'CRITICAL'].map(value => <option key={value} value={value}>{priorityLabel(value)}</option>)}</select>
        <select aria-label="Type filter" value={filters.request_type} onChange={e => setFilters(old => ({ ...old, request_type: e.target.value }))}><option value="">All types</option>{['BUG', 'CHANGE', 'FEATURE', 'SUPPORT'].map(value => <option key={value} value={value}>{typeLabel(value)}</option>)}</select>
        <select aria-label="Label filter" value={filters.label} onChange={e => setFilters(old => ({ ...old, label: e.target.value }))}><option value="">All labels</option>{board.data?.labels.map((label) => <option key={label.id} value={label.id}>{label.name}</option>)}</select>
      </div>
      {board.isPending ? <p className="muted">Loading requests…</p> : (
        <div className="request-board" aria-label="Request board">
          {COLUMNS.map(status => {
            const statusGroups = groups[status] ?? [{ stage: null, items: [] as BoardIssue[] }];
            const dragged = issues.find(item => item.id === draggedId);
            const blockedReason = dragged ? dropReason(dragged.status, status, staff) : null;
            const validTarget = blockedReason === null;
            return <section key={status} className="board-column" aria-disabled={!validTarget} onDragOver={event => {
              if (dragged && validTarget) event.preventDefault();
            }} onDrop={event => {
              event.preventDefault();
              setDraggedId(null);
              const issue = issues.find(item => item.id === Number(event.dataTransfer.getData('text/plain')));
              if (issue) transition(issue, status);
            }}>
              <h2><ColorChip color={colors.data?.statuses[status]}>{statusLabel(status)}</ColorChip><span>{statusGroups.reduce((count, group) => count + group.items.length, 0)}</span></h2>
              {blockedReason && (
                <p className="muted" role="status">{blockedReason}</p>
              )}
              {statusGroups.map(group => <section key={group.stage?.id ?? 'unassigned'} className="board-stage-group" aria-disabled={group.stage?.is_active === false} onDragOver={event => {
                if (dragged?.status !== status) return;
                event.stopPropagation();
                if (group.stage?.is_active !== false) event.preventDefault();
              }} onDrop={event => {
                if (dragged?.status !== status) return;
                event.preventDefault();
                event.stopPropagation();
                setDraggedId(null);
                const issue = issues.find(item => item.id === Number(event.dataTransfer.getData('text/plain')));
                if (issue?.status === status && group.stage?.is_active !== false) stageMove(issue, group.stage?.id ?? null);
              }}>
                <h3>{group.stage ? <ColorChip color={group.stage.color}>{group.stage.name}{group.stage.is_active === false && " (inactive)"}</ColorChip> : 'No sub-stage'} <span>{group.items.length}</span></h3>
                {group.items.map(issue => <Card key={issue.id} issue={{...issue, sla: slaByIssue.get(issue.id)}} stages={stages} colors={colors.data} onStage={stageMove} onStatus={transition} onDragStart={item => setDraggedId(item.id)} onDragEnd={() => setDraggedId(null)} />)}
              </section>)}
            </section>;
          })}
        </div>
      )}
      {startWork.isPending && <span className="sr-only" role="status">Updating request status</span>}
    </section>
  );
}
