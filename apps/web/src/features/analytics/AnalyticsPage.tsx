import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import type { components } from '../../api/generated/schema';
import { api } from '../../api/client';
import { errorMessage } from '../auth/hooks';
import { filterErrorMessage } from './helpers';
import type { PortalUser } from '../auth/roles';
import { Chart, type Series } from './charts/Chart';
import { useDisplayColors } from '../ui/useDisplayColors';
import { displayColor } from '../ui/colors';
import './analytics.css';

type Analytics = components['schemas']['Analytics'];
type Filters = { date_from: string; date_to: string; bank: string; product: string; request_type: string };
type RecordValue = Record<string, unknown>;

function yearRange() {
  const year = Number(new Intl.DateTimeFormat('en-US', { timeZone: 'Asia/Dhaka', year: 'numeric' }).format(new Date()));
  return { date_from: `${year}-01-01`, date_to: `${year}-12-31`, bank: '', product: '', request_type: '' };
}
const record = (value: unknown): RecordValue => value && typeof value === 'object' ? value as RecordValue : {};
const number = (value: unknown) => typeof value === 'number' ? value : 0;
const labelsOf = (rows: unknown[], field: string) => rows.map((row) => String(record(row)[field] ?? ''));

export function AnalyticsPage({ me }: { me: PortalUser }) {
  const staff = me.organization.kind === 'DATASOFT';
  const [filters, setFilters] = useState<Filters>(yearRange);
  const colors = useDisplayColors();
  const query = {
    date_from: filters.date_from,
    date_to: filters.date_to,
    ...(staff && filters.bank ? { bank: Number(filters.bank) } : {}),
    ...(filters.product ? { product: Number(filters.product) } : {}),
    ...(filters.request_type ? { request_type: filters.request_type } : {}),
  };
  const analytics = useQuery({
    queryKey: ['analytics', query],
    queryFn: async () => {
      const { data, error } = await api.GET('/api/reports/analytics/', { params: { query } });
      if (!data) throw new Error(filterErrorMessage(error));
      return data as Analytics;
    },
    retry: false,
  });
  const satisfaction = useQuery({
    queryKey: ['feedback-summary', staff ? filters.bank : 'self'],
    queryFn: async () => {
      const { data, error } = await api.GET('/api/feedback/summary/', { params: { query: staff && filters.bank ? { organization: Number(filters.bank) } : {} } });
      if (!data) throw new Error(errorMessage(error));
      return data;
    },
    retry: false,
  });
  const banks = useQuery({ queryKey: ['report', 'banks'], queryFn: async () => {
    const { data, error } = await api.GET('/api/reports/banks/');
    if (!data) throw new Error(errorMessage(error));
    return data;
  }, enabled: staff });
  const products = useQuery({ queryKey: ['products'], queryFn: async () => {
    const { data, error } = await api.GET('/api/products/');
    if (!data) throw new Error(errorMessage(error));
    return data;
  } });
  const data = analytics.data;
  const statusColors = record(colors.data?.statuses);
  const typeColors = record(colors.data?.request_types);
  const labelColors = record(colors.data?.labels);
  const productColors = record(colors.data?.products);
  const statusOrder = ['DRAFT', 'SUBMITTED', 'ACCEPTED', 'REJECTED', 'PENDING', 'IN_PROGRESS', 'AWAITING_VERIFICATION', 'VERIFIED', 'CLOSED'];
  const cumulative = (data?.cumulative_flow ?? []) as unknown as RecordValue[];
  const cumulativeLabels = labelsOf(cumulative, 'period');
  const cumulativeSeries: Series[] = statusOrder.map((status) => ({ label: status.replaceAll('_', ' '), color: displayColor(String(statusColors[status] ?? '')), values: cumulative.map((row) => number(row[status])) }));
  const createdClosed = (data?.created_vs_closed ?? []) as unknown as RecordValue[];
  const distribution = record(data?.distributions);
  const statusCounts = record(distribution.status);
  const typeCounts = record(distribution.type);
  const priorities = record(distribution.priority);
  const backlog = number(record(data?.kpis).open_backlog);
  const periods = cumulativeLabels;
  const change = <K extends keyof Filters>(key: K, value: Filters[K]) => setFilters((current) => ({ ...current, [key]: value }));
  const weekly = (key: string): Series => ({ label: key, color: key === 'created' ? '#2563EB' : key === 'closed' ? '#14B8A6' : '#7C3AED', values: createdClosed.map((row) => number(row[key])) });
  const cycle = (data?.cycle_time ?? []) as unknown as RecordValue[];
  const aging = (data?.aging_wip ?? []) as unknown as RecordValue[];
  const distributions = Object.entries({ status: statusCounts, type: typeCounts, priority: priorities, ...(staff && distribution.bank ? { bank: record(distribution.bank) } : {}), product: record(distribution.product), label: record(distribution.label) });
  const distributionColor = (group: string, label: string, index: number) => {
    const colorMap = group === 'status' ? statusColors : group === 'type' ? typeColors : group === 'label' ? labelColors : group === 'product' ? productColors : {};
    return displayColor(String(colorMap[label] ?? ['#2563EB', '#14B8A6', '#F59E0B', '#7C3AED'][index % 4]));
  };

  return <section className="analytics-page">
    <header className="analytics-heading"><div><p className="eyebrow">SERVICE PERFORMANCE</p><h1>Analytics</h1><p className="muted">Request flow, service levels and delivery health for the selected period.</p></div></header>
    <div className="analytics-filters" aria-label="Analytics filters">
      <label>From<input aria-label="Date from" type="date" value={filters.date_from} onChange={(event) => change('date_from', event.target.value)} /></label>
      <label>Through<input aria-label="Date to" type="date" value={filters.date_to} onChange={(event) => change('date_to', event.target.value)} /></label>
      {staff && <label>Bank<select aria-label="Analytics bank" value={filters.bank} onChange={(event) => change('bank', event.target.value)}><option value="">All banks</option>{banks.data?.map((bank) => <option key={bank.id} value={bank.id}>{bank.name}</option>)}</select></label>}
      <label>Product<select aria-label="Analytics product" value={filters.product} onChange={(event) => change('product', event.target.value)}><option value="">All products</option>{products.data?.map((product) => <option key={product.id} value={product.id}>{product.name}</option>)}</select></label>
      <label>Request type<select aria-label="Analytics request type" value={filters.request_type} onChange={(event) => change('request_type', event.target.value)}><option value="">All types</option>{['BUG', 'CHANGE', 'FEATURE', 'SUPPORT'].map((type) => <option key={type} value={type}>{type}</option>)}</select></label>
    </div>
    {analytics.isError && <p className="alert error" role="alert">{analytics.error.message}</p>}
    {analytics.isPending ? <p>Loading analytics…</p> : data && <>
      <div className="analytics-kpis">
        <Kpi label="Open backlog" value={backlog.toLocaleString()} note="Requests still in progress" />
        <Kpi label="Median first response" value={`${number(record(data.response_time).overall && record(record(data.response_time).overall).median).toLocaleString()} h`} note="Submitted to intake decision" />
        <Kpi label="Median resolution" value={`${number(record(record(data.resolution_time).overall).median).toLocaleString()} h`} note="Submitted to closure" />
        <Kpi label="On-time delivery" value={`${number(record(data.kpis).on_time_delivery_percent)}%`} note="Delivered by tentative date" />
        <Kpi label="Reopen rate" value={`${number(record(data.kpis).reopen_rate_percent)}%`} note="Share of requests closed and then reopened in this period" />
      </div>
      <div className="analytics-grid">
        <Chart title="Created vs closed" labels={labelsOf(createdClosed, 'period')} series={[weekly('created'), weekly('closed')]} kind="bar" />
        <Chart title="Open backlog by week" labels={labelsOf(createdClosed, 'period')} series={[weekly('open_backlog')]} kind="area" />
        <Chart title="Cumulative flow" labels={periods} series={cumulativeSeries} kind="stackedArea" height={230} />
        <Chart title="Weekly throughput" labels={labelsOf((data.throughput ?? []) as unknown as RecordValue[], 'period')} series={[{ label: 'Closed', color: '#0F766E', values: ((data.throughput ?? []) as unknown as RecordValue[]).map((row) => number(row.count)) }]} kind="area" />
        {distributions.map(([group, values]) => {
          const names = Object.keys(values);
          return <Chart key={group} title={`Requests by ${group}`} labels={names} series={[{ label: 'Requests', color: '#2563EB', colors: names.map((name, index) => distributionColor(group, name, index)), values: Object.values(values).map(number) }]} kind="bar" />;
        })}
        <Chart title="Cycle time per closed request (days)" labels={cycle.map((row) => String(row.id))} series={[{ label: 'Days', color: '#7C3AED', values: cycle.map((row) => number(row.cycle_days)) }]} kind="scatter" />
      </div>
      <div className="analytics-grid">
        {distributions.map(([title, values]) => <div className="analytics-card" key={title}><h2>By {title}</h2><table><tbody>{Object.entries(values).map(([label, value], index) => <tr key={label}><th><i className="analytics-swatch" style={{ backgroundColor: distributionColor(title, label, index) }} />{label.replaceAll('_', ' ')}</th><td>{number(value).toLocaleString()}</td></tr>)}</tbody></table></div>)}
        <div className="analytics-card"><h2>Aging work in progress</h2>{aging.length ? <table><thead><tr><th>Request</th><th>Status</th><th>Days</th><th>Age flag</th></tr></thead><tbody>{aging.map((row) => <tr key={String(row.id)}><th>{String(row.id)}</th><td>{String(row.status).replaceAll('_', ' ')}</td><td>{number(row.days)}</td><td>{row.above_85th_percentile ? 'Above 85th percentile' : '—'}</td></tr>)}</tbody></table> : <p className="muted">No open work in this period.</p>}</div>
        <div className="analytics-card"><h2>Service levels</h2><p>First response: {number(record(data.sla).response_met)} met · {number(record(data.sla).response_breached)} breached</p><p>Delivery: {number(record(data.sla).delivery_on_time)} on time · {number(record(data.sla).delivery_late)} late</p><p>Verification failed: {number(record(data.verification_failed_rate).failed)}</p></div>
        <div className="analytics-card" aria-label="Customer satisfaction"><h2>Customer satisfaction</h2>
          {satisfaction.isError && <p className="alert error" role="alert">{satisfaction.error.message}</p>}
          {satisfaction.data && <><p>Average: {satisfaction.data.average ?? '—'} / 5 · {satisfaction.data.count} ratings</p>
            <div aria-label="Rating distribution">{Object.entries(satisfaction.data.distribution).map(([score, count]) => <div key={score} style={{ display: 'grid', gridTemplateColumns: '2rem 1fr 2rem', gap: '.5rem', alignItems: 'center' }}><span>{score} ★</span><svg aria-hidden="true" viewBox="0 0 100 8" width="100%" height="12"><rect width="100" height="8" rx="4" fill="#e2e8f0" /><rect width={satisfaction.data?.count ? Math.round(count / satisfaction.data.count * 100) : 0} height="8" rx="4" fill="#f59e0b" /></svg><span>{count}</span></div>)}</div>
            <h3>Recent comments</h3>{satisfaction.data.recent_comments.length ? satisfaction.data.recent_comments.map(item => <p className="prewrap" key={item.id}><strong>{item.issue_reference ?? `Request ${item.issue}`}:</strong> {item.comment}</p>) : <p className="muted">No comments yet.</p>}
          </>}
        </div>
        {staff && <div className="analytics-card"><h2>Workload by assignee</h2><Breakdown values={record(data.workload)} /><h2>Suggestion feedback</h2><Breakdown values={record(data.suggestion_acceptance)} /></div>}
      </div>
    </>}
  </section>;
}

function Kpi({ label, value, note }: { label: string; value: string; note: string }) {
  return <article className="analytics-kpi"><span>{label}</span><strong>{value}</strong><small>{note}</small></article>;
}

function Breakdown({ values }: { values: RecordValue }) {
  return <table><tbody>{Object.entries(values).map(([key, value]) => {
    const nested = record(value);
    const text = Object.keys(nested).length
      ? `${number(nested.accepted)} accepted · ${number(nested.rejected)} rejected · ${number(nested.rate_percent)}%`
      : number(value).toLocaleString();
    return <tr key={key}><th>{key.replaceAll('_', ' ')}</th><td>{text}</td></tr>;
  })}</tbody></table>;
}
