import { useState, type FormEvent } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../../api/client';
import { errorMessage } from '../auth/hooks';
import { PageHeader } from '../ui/PageHeader';
import {
  ALERT_EVENTS,
  ALERT_KINDS,
  eventLabels,
  toggleEvent,
  webhookUrlProblem,
  type AlertEvent,
  type AlertKind,
} from './alertChannels';

const KEY = ['admin-alert-channels'];

function NewChannelForm() {
  const qc = useQueryClient();
  const [name, setName] = useState('');
  const [kind, setKind] = useState<AlertKind>('discord');
  const [url, setUrl] = useState('');
  const [events, setEvents] = useState<AlertEvent[]>(['created', 'escalated', 'sla_breached']);
  const [touched, setTouched] = useState(false);
  const problem = webhookUrlProblem(kind, url);
  const create = useMutation({
    mutationFn: async () => {
      const { data, error } = await api.POST('/api/alert-channels/', {
        body: { name, kind, webhook_url: url.trim(), events, is_active: true },
      });
      if (!data) throw new Error(errorMessage(error));
    },
    onSuccess: () => {
      setName('');
      setUrl('');
      setTouched(false);
      qc.invalidateQueries({ queryKey: KEY });
    },
  });
  const submit = (event: FormEvent) => {
    event.preventDefault();
    setTouched(true);
    if (!problem) create.mutate();
  };
  const placeholder = ALERT_KINDS.find(item => item.value === kind)?.placeholder;

  return (
    <form className="card form-grid" onSubmit={submit}>
      <label>
        Name
        <input value={name} onChange={event => setName(event.target.value)} required maxLength={80} placeholder="Support on-call" />
      </label>
      <label>
        Platform
        <select value={kind} onChange={event => setKind(event.target.value as AlertKind)}>
          {ALERT_KINDS.map(item => (
            <option key={item.value} value={item.value}>{item.label}</option>
          ))}
        </select>
      </label>
      <label>
        Webhook URL
        <input
          type="password"
          autoComplete="off"
          value={url}
          onChange={event => setUrl(event.target.value)}
          onBlur={() => setTouched(true)}
          placeholder={placeholder}
          aria-invalid={touched && Boolean(problem)}
          required
        />
        <span className="muted small">Stored on the server and never shown again. Treat it like a password.</span>
      </label>
      {touched && problem && <p className="alert error small" role="alert">{problem}</p>}
      <fieldset className="stack">
        <legend>Send alerts for</legend>
        {ALERT_EVENTS.map(item => (
          <label key={item.value} className="checkbox">
            <input
              type="checkbox"
              checked={events.includes(item.value)}
              onChange={() => setEvents(current => toggleEvent(current, item.value))}
            />
            {item.label} <span className="muted small">— {item.hint}</span>
          </label>
        ))}
      </fieldset>
      {create.isError && <p className="alert error" role="alert">{create.error.message}</p>}
      <button className="btn primary" disabled={create.isPending}>Add channel</button>
    </form>
  );
}

export function AlertsAdminPage() {
  const qc = useQueryClient();
  const [result, setResult] = useState<{ id: number; ok: boolean; text: string } | null>(null);
  const channels = useQuery({
    queryKey: KEY,
    queryFn: async () => {
      const { data, error } = await api.GET('/api/alert-channels/');
      if (!data) throw new Error(errorMessage(error));
      return data;
    },
  });
  const update = useMutation({
    mutationFn: async ({ id, is_active }: { id: number; is_active: boolean }) => {
      const { data, error } = await api.PATCH('/api/alert-channels/{id}/', { params: { path: { id } }, body: { is_active } });
      if (!data) throw new Error(errorMessage(error));
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: KEY }),
  });
  const remove = useMutation({
    mutationFn: async (id: number) => {
      const { error } = await api.DELETE('/api/alert-channels/{id}/', { params: { path: { id } } });
      if (error) throw new Error(errorMessage(error));
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: KEY }),
  });
  const test = useMutation({
    mutationFn: async (id: number) => {
      const { data, error } = await api.POST('/api/alert-channels/{id}/test/', { params: { path: { id } } });
      if (data) return { id, ok: true, text: data.detail };
      return { id, ok: false, text: errorMessage(error) };
    },
    onSuccess: setResult,
  });

  return (
    <section className="stack">
      <PageHeader
        title="Team chat alerts"
        subtitle="Post new, escalated and SLA-breached requests to Discord or Slack. Messages contain only the request ID, title, priority and a link."
      />
      <NewChannelForm />
      {channels.isError && <p className="alert error">{channels.error.message}</p>}
      <div className="card table-wrap">
        <table>
          <thead>
            <tr><th>Channel</th><th>Events</th><th>Status</th><th /></tr>
          </thead>
          <tbody>
            {(channels.data ?? []).map(channel => (
              <tr key={channel.id}>
                <td>
                  <strong>{channel.name}</strong>
                  <div className="muted small">
                    {channel.kind === 'slack' ? 'Slack' : 'Discord'} · {channel.webhook_hint}
                  </div>
                </td>
                <td>{eventLabels(channel.events)}</td>
                <td>{channel.is_active ? 'Active' : 'Paused'}</td>
                <td className="actions">
                  <button className="btn small" disabled={test.isPending} onClick={() => test.mutate(channel.id)}>
                    Send test
                  </button>
                  <button className="btn small" onClick={() => update.mutate({ id: channel.id, is_active: !channel.is_active })}>
                    {channel.is_active ? 'Pause' : 'Resume'}
                  </button>
                  <button
                    className="btn small danger"
                    onClick={() => {
                      if (window.confirm(`Delete the alert channel "${channel.name}"?`)) remove.mutate(channel.id);
                    }}
                  >
                    Delete
                  </button>
                  {result?.id === channel.id && (
                    <p className={`small ${result.ok ? 'muted' : 'alert error'}`} role="status">{result.text}</p>
                  )}
                </td>
              </tr>
            ))}
            {channels.data?.length === 0 && (
              <tr><td colSpan={4} className="muted">No alert channels yet.</td></tr>
            )}
          </tbody>
        </table>
      </div>
      <p className="muted small">
        Alerts are sent from the outbox right after the change, and retried by <code>process_outbox</code>.
        SLA breaches are found by <code>check_sla_alerts</code> (run it on a schedule).
      </p>
    </section>
  );
}
