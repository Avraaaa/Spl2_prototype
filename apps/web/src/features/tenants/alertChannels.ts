export type AlertEvent = 'created' | 'escalated' | 'sla_breached';
export type AlertKind = 'discord' | 'slack';

export const ALERT_EVENTS: { value: AlertEvent; label: string; hint: string }[] = [
  { value: 'created', label: 'New request', hint: 'A bank submits a request.' },
  { value: 'escalated', label: 'Escalated', hint: 'Verification failed or a closed request was reopened.' },
  { value: 'sla_breached', label: 'SLA breached', hint: 'Response due date or tentative delivery date missed.' },
];

export const ALERT_KINDS: { value: AlertKind; label: string; placeholder: string }[] = [
  { value: 'discord', label: 'Discord', placeholder: 'https://discord.com/api/webhooks/…' },
  { value: 'slack', label: 'Slack', placeholder: 'https://hooks.slack.com/services/…' },
];

/** Toggle one event in a selection, keeping the canonical order. */
export function toggleEvent(selected: readonly AlertEvent[], event: AlertEvent): AlertEvent[] {
  const next = new Set(selected);
  if (next.has(event)) next.delete(event);
  else next.add(event);
  return ALERT_EVENTS.map(item => item.value).filter(value => next.has(value));
}

/** Client-side hint only; Django validates the URL and never returns it. */
export function webhookUrlProblem(kind: AlertKind, url: string): string | null {
  const value = url.trim();
  if (!value) return 'Paste the webhook URL.';
  let parsed: URL;
  try {
    parsed = new URL(value);
  } catch {
    return 'This is not a valid URL.';
  }
  const ok =
    kind === 'discord'
      ? ['discord.com', 'discordapp.com', 'ptb.discord.com', 'canary.discord.com'].includes(parsed.hostname) &&
        parsed.pathname.startsWith('/api/webhooks/')
      : parsed.hostname === 'hooks.slack.com' && parsed.pathname.startsWith('/services/');
  if (parsed.protocol !== 'https:' || !ok) {
    return `Paste the HTTPS webhook URL that ${kind === 'discord' ? 'Discord' : 'Slack'} gave you.`;
  }
  return null;
}

export function eventLabels(events: readonly string[]): string {
  const labels = ALERT_EVENTS.filter(item => events.includes(item.value)).map(item => item.label);
  return labels.length ? labels.join(', ') : 'No events';
}
