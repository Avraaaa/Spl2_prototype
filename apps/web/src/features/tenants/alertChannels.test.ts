import { describe, expect, it } from 'vitest';
import { eventLabels, toggleEvent, webhookUrlProblem } from './alertChannels';

describe('alert channel helpers', () => {
  it('toggles events in canonical order', () => {
    expect(toggleEvent([], 'sla_breached')).toEqual(['sla_breached']);
    expect(toggleEvent(['sla_breached'], 'created')).toEqual(['created', 'sla_breached']);
    expect(toggleEvent(['created', 'escalated'], 'created')).toEqual(['escalated']);
  });

  it('accepts only the platform webhook URL', () => {
    expect(webhookUrlProblem('discord', 'https://discord.com/api/webhooks/1/abc')).toBeNull();
    expect(webhookUrlProblem('discord', 'https://discordapp.com/api/webhooks/1/abc')).toBeNull();
    expect(webhookUrlProblem('slack', 'https://hooks.slack.com/services/T/B/x')).toBeNull();
    expect(webhookUrlProblem('discord', '')).toBe('Paste the webhook URL.');
    expect(webhookUrlProblem('discord', 'not a url')).toBe('This is not a valid URL.');
    expect(webhookUrlProblem('discord', 'http://discord.com/api/webhooks/1/abc')).toContain('Discord');
    expect(webhookUrlProblem('discord', 'https://discord.com.evil.test/api/webhooks/1')).toContain('Discord');
    expect(webhookUrlProblem('slack', 'https://discord.com/api/webhooks/1/abc')).toContain('Slack');
  });

  it('labels events', () => {
    expect(eventLabels(['sla_breached', 'created'])).toBe('New request, SLA breached');
    expect(eventLabels([])).toBe('No events');
  });
});
