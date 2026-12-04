import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../../api/client';
import { errorMessage } from '../auth/hooks';
import { useBanks } from '../issues/hooks';
import { PageHeader } from '../ui/PageHeader';

type Policy = { id: number; organization: number | null; organization_name: string | null; priority: string; first_response_hours: number; resolution_hours: number; at_risk_percent: number; is_active: boolean };

export function SlaAdminPage() {
  const qc = useQueryClient();
  const banks = useBanks(true);
  const policies = useQuery({ queryKey: ['sla-policies'], queryFn: async () => {
    const { data, error } = await api.GET('/api/sla/policies/');
    if (!data) throw new Error(errorMessage(error));
    return data as Policy[];
  } });
  const [organization, setOrganization] = useState('');
  const [priority, setPriority] = useState('HIGH');
  const [response, setResponse] = useState(4);
  const [resolution, setResolution] = useState(24);
  const [risk, setRisk] = useState(75);
  const [active, setActive] = useState(true);
  const selected = (policies.data ?? []).find(item => item.priority === priority && String(item.organization ?? '') === organization);
  const save = useMutation({ mutationFn: async ({ id, policy }: { id?: number; policy: Partial<Policy> }) => {
    const result = id
      ? await api.PATCH('/api/sla/policies/{policy_id}/', { params: { path: { policy_id: id } }, body: policy as never })
      : await api.POST('/api/sla/policies/', { body: policy as never });
    const { data, error } = result;
    if (!data) throw new Error(errorMessage(error));
  }, onSuccess: () => { void qc.invalidateQueries({ queryKey: ['sla-policies'] }); } });
  const remove = useMutation({ mutationFn: async (id: number) => {
    const { error } = await api.DELETE('/api/sla/policies/{policy_id}/', { params: { path: { policy_id: id } } });
    if (error) throw new Error(errorMessage(error));
  }, onSuccess: () => { void qc.invalidateQueries({ queryKey: ['sla-policies'] }); } });
  return <section className="stack"><PageHeader title="SLA policies" subtitle="Set calendar-hour response and resolution targets by bank and priority." />
    {policies.isError && <p className="alert error">{policies.error.message}</p>}
    {save.isError && <p className="alert error">{save.error.message}</p>}
    <form className="card toolbar" onSubmit={event => { event.preventDefault(); const policy = { organization: organization ? Number(organization) : null, priority, first_response_hours: response, resolution_hours: resolution, at_risk_percent: risk, is_active: active }; save.mutate({ id: selected?.id, policy }); }}>
      <select aria-label="Bank policy" value={organization} onChange={event => setOrganization(event.target.value)}><option value="">Default for all banks</option>{(banks.data ?? []).map(bank => <option key={bank.id} value={bank.id}>{bank.name}</option>)}</select>
      <select aria-label="Priority" value={priority} onChange={event => setPriority(event.target.value)}>{['LOW', 'MEDIUM', 'HIGH', 'CRITICAL'].map(value => <option key={value}>{value}</option>)}</select>
      <label>Response hours<input type="number" min="1" value={response} onChange={event => setResponse(Number(event.target.value))} /></label>
      <label>Resolution hours<input type="number" min="1" value={resolution} onChange={event => setResolution(Number(event.target.value))} /></label>
      <label>At risk %<input type="number" min="1" max="99" value={risk} onChange={event => setRisk(Number(event.target.value))} /></label>
      <label><input type="checkbox" checked={active} onChange={event => setActive(event.target.checked)} /> Active</label>
      <button className="btn primary" disabled={save.isPending}>{selected ? 'Update policy' : 'Add policy'}</button>
    </form>
    {remove.isError && <p className="alert error">{remove.error.message}</p>}
    <div className="card"><table><thead><tr><th>Bank</th><th>Priority</th><th>Response</th><th>Resolution</th><th>At risk</th><th>Active</th><th>Actions</th></tr></thead><tbody>{(policies.data ?? []).map(policy => <tr key={policy.id}><td>{policy.organization_name ?? 'Default'}</td><td>{policy.priority}</td><td>{policy.first_response_hours}h</td><td>{policy.resolution_hours}h</td><td>{policy.at_risk_percent}%</td><td>{policy.is_active ? 'Yes' : 'No'}</td><td><button type="button" className="btn small" onClick={() => { setOrganization(String(policy.organization ?? '')); setPriority(policy.priority); setResponse(policy.first_response_hours); setResolution(policy.resolution_hours); setRisk(policy.at_risk_percent); setActive(policy.is_active); }}>Edit</button> <button type="button" className="btn small" disabled={remove.isPending} onClick={() => { if (window.confirm('Delete this SLA policy?')) remove.mutate(policy.id); }}>Delete</button></td></tr>)}</tbody></table></div>
  </section>;
}
