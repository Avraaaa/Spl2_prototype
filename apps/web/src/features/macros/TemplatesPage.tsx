import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../../api/client';
import type { components } from '../../api/generated/schema';
import { errorMessage } from '../auth/hooks';
import type { PortalUser } from '../auth/roles';
import { EmptyState, ErrorState } from '../ui/EmptyState';

type ReplyTemplate = components['schemas']['ReplyTemplate'];
type TemplateWrite = components['schemas']['ReplyTemplateWriteRequest'];
type TemplateEdit = components['schemas']['PatchedReplyTemplateEditRequest'];

const emptyDraft = { name: '', body: '', category: '', is_shared: false };

export function TemplatesPage({ me }: { me: PortalUser }) {
  const queryClient = useQueryClient();
  const key = ['reply-templates', me.id] as const;
  const [draft, setDraft] = useState(emptyDraft);
  const [editing, setEditing] = useState<number | null>(null);
  const [error, setError] = useState('');
  const templates = useQuery({
    queryKey: key,
    queryFn: async () => {
      const { data, error: apiError } = await api.GET('/api/macros/templates/');
      if (!data) throw new Error(errorMessage(apiError));
      return data;
    },
  });
  const save = useMutation({
    mutationFn: async () => {
      if (editing !== null) {
        const body: TemplateEdit = { ...draft };
        const { data, error: apiError } = await api.PATCH('/api/macros/templates/{id}/', { params: { path: { id: editing } }, body });
        if (!data) throw new Error(errorMessage(apiError));
        return data;
      }
      const body: TemplateWrite = draft;
      const { data, error: apiError } = await api.POST('/api/macros/templates/', { body });
      if (!data) throw new Error(errorMessage(apiError));
      return data;
    },
    onSuccess: () => {
      setDraft(emptyDraft);
      setEditing(null);
      setError('');
      queryClient.invalidateQueries({ queryKey: key });
    },
    onError: reason => setError(reason.message),
  });
  const remove = useMutation({
    mutationFn: async (id: number) => {
      const { response, error: apiError } = await api.DELETE('/api/macros/templates/{id}/', { params: { path: { id } } });
      if (!response.ok) throw new Error(errorMessage(apiError));
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: key }),
    onError: reason => setError(reason.message),
  });
  const beginEdit = (template: ReplyTemplate) => {
    setDraft({ name: template.name, body: template.body, category: template.category ?? '', is_shared: template.is_shared ?? false });
    setEditing(template.id);
    setError('');
  };
  return (
    <section className="stack">
      <header className="page-head"><div><p className="eyebrow">DataSoft console</p><h1>Reply templates</h1></div></header>
      <form className="card stack" onSubmit={event => { event.preventDefault(); save.mutate(); }}>
        <h2>{editing === null ? 'New template' : 'Edit template'}</h2>
        <label>Name<input required maxLength={120} value={draft.name} onChange={event => setDraft({ ...draft, name: event.target.value })} /></label>
        <label>Category<input maxLength={100} value={draft.category} onChange={event => setDraft({ ...draft, category: event.target.value })} /></label>
        <label>Reply<textarea required maxLength={4000} rows={6} value={draft.body} onChange={event => setDraft({ ...draft, body: event.target.value })} /></label>
        <label className="inline"><input type="checkbox" checked={draft.is_shared} onChange={event => setDraft({ ...draft, is_shared: event.target.checked })} /> Share with all DataSoft staff</label>
        {error && <p className="alert error" role="alert">{error}</p>}
        {templates.isError && <ErrorState error={templates.error} />}
        <div className="actions"><button className="btn primary" disabled={save.isPending}>{save.isPending ? 'Saving…' : editing === null ? 'Create template' : 'Save template'}</button>{editing !== null && <button type="button" className="btn ghost" onClick={() => { setEditing(null); setDraft(emptyDraft); }}>Cancel</button>}</div>
      </form>
      <section className="card stack" aria-label="Available templates">
        <h2>Templates</h2>
        {templates.isPending && <p className="muted">Loading templates…</p>}
        {templates.data?.length === 0 && <EmptyState>No reply templates yet.</EmptyState>}
        {(templates.data ?? []).map(template => (
          <article className="comment stack" key={template.id}>
            <div className="page-head"><div><strong>{template.name}</strong><p className="muted">{template.category || 'Uncategorized'} · {template.is_shared ? 'Shared with staff' : 'Private'}</p></div>
              {template.owner === me.id && <div className="actions"><button type="button" className="btn small" onClick={() => beginEdit(template)}>Edit</button><button type="button" className="btn small danger" disabled={remove.isPending} onClick={() => remove.mutate(template.id)}>Delete</button></div>}
            </div>
            <p className="prewrap">{template.body}</p>
          </article>
        ))}
      </section>
    </section>
  );
}
