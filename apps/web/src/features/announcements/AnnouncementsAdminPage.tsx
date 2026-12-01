import { useState, type FormEvent } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../../api/client';
import { errorMessage } from '../auth/hooks';
import { PageHeader } from '../ui/PageHeader';

const KEY = ['announcements-admin'];
const severities = ['INFO', 'MAINTENANCE', 'KNOWN_ISSUE', 'OUTAGE', 'RESOLVED'] as const;
type Severity = (typeof severities)[number];
type Audience = 'ALL' | 'SELECTED';

function dhakaInput(value?: string | null): string {
  if (!value) return '';
  const parts = new Intl.DateTimeFormat('en-CA', {
    timeZone: 'Asia/Dhaka', year: 'numeric', month: '2-digit', day: '2-digit',
    hour: '2-digit', minute: '2-digit', hourCycle: 'h23',
  }).formatToParts(new Date(value));
  const part = (type: string) => parts.find(item => item.type === type)?.value ?? '';
  return `${part('year')}-${part('month')}-${part('day')}T${part('hour')}:${part('minute')}`;
}

function dhakaIso(value: string): string {
  return new Date(`${value}:00+06:00`).toISOString();
}

export function AnnouncementsAdminPage() {
  const qc = useQueryClient();
  const [title, setTitle] = useState('');
  const [body, setBody] = useState('');
  const [severity, setSeverity] = useState<Severity>('INFO');
  const [product, setProduct] = useState('');
  const [audience, setAudience] = useState<Audience>('ALL');
  const [organizationIds, setOrganizationIds] = useState<number[]>([]);
  const [startsAt, setStartsAt] = useState('');
  const [endsAt, setEndsAt] = useState('');
  const [editId, setEditId] = useState<number | null>(null);
  const [isActive, setIsActive] = useState(true);

  const rows = useQuery({
    queryKey: KEY,
    queryFn: async () => {
      const { data, error } = await api.GET('/api/announcements/');
      if (!data) throw new Error(errorMessage(error));
      return data;
    },
  });
  const banks = useQuery({
    queryKey: ['announcement-organizations'],
    queryFn: async () => {
      const { data, error } = await api.GET('/api/announcements/organizations/');
      if (!data) throw new Error(errorMessage(error));
      return data;
    },
  });
  const products = useQuery({
    queryKey: ['products'],
    queryFn: async () => {
      const { data, error } = await api.GET('/api/products/');
      if (!data) throw new Error(errorMessage(error));
      return data;
    },
  });

  function resetForm() {
    setTitle('');
    setBody('');
    setSeverity('INFO');
    setProduct('');
    setAudience('ALL');
    setOrganizationIds([]);
    setStartsAt('');
    setEndsAt('');
    setEditId(null);
    setIsActive(true);
    create.reset();
  }

  const create = useMutation({
    mutationFn: async () => {
      if (audience === 'SELECTED' && organizationIds.length === 0) {
        throw new Error('Choose at least one bank, or select All banks.');
      }
      const payload = {
        title,
        body,
        severity,
        product: product ? Number(product) : null,
        organization_ids: audience === 'ALL' ? [] : organizationIds,
        starts_at: dhakaIso(startsAt),
        ends_at: endsAt ? dhakaIso(endsAt) : null,
        is_active: isActive,
      };
      const { data, error } = editId
        ? await api.PATCH('/api/announcements/{announcement_id}/', {
          params: { path: { announcement_id: editId } }, body: payload,
        })
        : await api.POST('/api/announcements/', { body: payload });
      if (!data) throw new Error(errorMessage(error));
    },
    onSuccess: () => {
      resetForm();
      qc.invalidateQueries({ queryKey: KEY });
      qc.invalidateQueries({ queryKey: ['active-announcements'] });
    },
  });
  const setActive = useMutation({
    mutationFn: async ({ id, active }: { id: number; active: boolean }) => {
      const { data, error } = await api.PATCH('/api/announcements/{announcement_id}/', {
        params: { path: { announcement_id: id } }, body: { is_active: active },
      });
      if (!data) throw new Error(errorMessage(error));
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: KEY });
      qc.invalidateQueries({ queryKey: ['active-announcements'] });
    },
  });

  function edit(item: NonNullable<typeof rows.data>[number]) {
    setEditId(item.id);
    setTitle(item.title);
    setBody(item.body);
    setSeverity(item.severity as Severity);
    setProduct(String(item.product ?? ''));
    const selected = item.organization_ids ?? [];
    setAudience(selected.length ? 'SELECTED' : 'ALL');
    setOrganizationIds(selected);
    setStartsAt(dhakaInput(item.starts_at));
    setEndsAt(dhakaInput(item.ends_at));
    setIsActive(item.is_active ?? false);
    create.reset();
  }

  return (
    <section className="stack">
      <PageHeader title="Announcements" subtitle="Publish service updates for all banks or selected organizations." />
      <form className="card form-grid" onSubmit={(event: FormEvent) => { event.preventDefault(); create.mutate(); }}>
        <label>Title<input required maxLength={200} value={title} onChange={event => setTitle(event.target.value)} /></label>
        <label>Message<textarea required maxLength={4000} value={body} onChange={event => setBody(event.target.value)} /></label>
        <label>Severity<select value={severity} onChange={event => setSeverity(event.target.value as Severity)}>{severities.map(value => <option key={value}>{value}</option>)}</select></label>
        <label>Product (optional)<select value={product} onChange={event => setProduct(event.target.value)}><option value="">All products</option>{(products.data ?? []).map(item => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>
        <fieldset className="stack">
          <legend>Audience</legend>
          <label><input type="radio" checked={audience === 'ALL'} onChange={() => setAudience('ALL')} /> All banks</label>
          <label><input type="radio" checked={audience === 'SELECTED'} onChange={() => setAudience('SELECTED')} /> Chosen banks</label>
          {audience === 'SELECTED' && (banks.data ?? []).map(bank => (
            <label key={bank.id}>
              <input type="checkbox" checked={organizationIds.includes(bank.id)} onChange={event => setOrganizationIds(ids => event.target.checked ? [...ids, bank.id] : ids.filter(id => id !== bank.id))} />
              {bank.name} ({bank.code})
            </label>
          ))}
          {audience === 'SELECTED' && banks.isError && <p role="alert" className="alert error">{banks.error.message}</p>}
          {audience === 'SELECTED' && organizationIds.length === 0 && <p className="alert warning">Choose one or more banks before saving.</p>}
        </fieldset>
        <label>Starts (Dhaka time)<input required type="datetime-local" value={startsAt} onChange={event => setStartsAt(event.target.value)} /></label>
        <label>Ends (Dhaka time, optional)<input type="datetime-local" value={endsAt} onChange={event => setEndsAt(event.target.value)} /></label>
        <label><input type="checkbox" checked={isActive} onChange={event => setIsActive(event.target.checked)} /> Active</label>
        {create.isError && <p className="alert error" role="alert">{create.error.message}</p>}
        <button className="btn primary" disabled={create.isPending || banks.isLoading || (audience === 'SELECTED' && organizationIds.length === 0)}>{editId ? 'Save changes' : 'Publish announcement'}</button>
        {editId && <button type="button" className="btn" onClick={resetForm}>Cancel edit</button>}
      </form>
      {rows.isError && <p className="alert error" role="alert">{rows.error.message}</p>}
      {setActive.isError && <p className="alert error" role="alert">{setActive.error.message}</p>}
      {(rows.data ?? []).map(item => (
        <article className="card" key={item.id}>
          <strong>{item.title}</strong>
          <p>{item.severity} · {item.is_active ? 'Active' : 'Inactive'}</p>
          <p>{item.body}</p>
          <button className="btn" type="button" onClick={() => edit(item)}>Edit</button>
          <button className="btn" type="button" disabled={setActive.isPending} onClick={() => setActive.mutate({ id: item.id, active: !item.is_active })}>
            {item.is_active ? 'Deactivate' : 'Reactivate'}
          </button>
        </article>
      ))}
    </section>
  );
}
