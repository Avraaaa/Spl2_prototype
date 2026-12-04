# Team chat alerts (Discord and Slack)

DataSoft administrators connect a Discord or Slack channel under **Admin → Team chat alerts**:
paste the channel's webhook URL, choose the events, and press **Send test**.

## Events

| Event | When |
|---|---|
| New request | A bank submits a request (drafts are never sent). |
| Escalated | The bank's verifier fails verification, or a closed request is reopened. Priority cannot change after submission, so these are the escalation points. |
| SLA breached | A submitted request passes its response due date (Admin → Products → response periods), or an accepted request passes its tentative delivery date without delivery. One alert per breach, only for breaches that began in the last `SLA_ALERT_LOOKBACK_DAYS` (default 2), so an old backlog is never posted. If one run finds more than `SLA_ALERT_MAX_INDIVIDUAL` (default 5) new breaches for a channel, it posts a single summary ("334 requests breached their SLA: SR-…, and 329 more") linking to the dashboard. |

## What is sent

Only the request reference, title, priority and a link to the portal (`PORTAL_BASE_URL`).
Titles are masked when a draft is saved. No bank name, description, comments or attachments are sent.
Discord messages disable all mentions; Slack control sequences are escaped.

## Delivery

Alerts are written to the outbox in the same transaction as the request change, then sent right
after commit in the background. When Discord or Slack answers HTTP 429, the worker waits as long as the platform asks (`Retry-After`) without using up an attempt, and stops that run. Other failures are retried with backoff by `process_outbox` (5 attempts,
then dead). Only the HTTP status or error type is stored, never the URL.

```
node scripts/dev.mjs alerts     # check_sla_alerts, then process_outbox
```

`node scripts/dev.mjs` already runs this every 15 minutes (`ALERTS_INTERVAL_MINUTES`) while the app
is running. On a server that is not started through the launcher, schedule it, e.g. every 15
minutes with Windows Task Scheduler:

```
schtasks /Create /SC MINUTE /MO 15 /TN "DataSoft alerts" /TR "cmd /c cd /d D:\Spl2_prototype && node scripts/dev.mjs alerts"
```

Settings: `ALERT_WEBHOOKS_ENABLED` (default 1) turns sending off; `ALERT_WEBHOOKS_IMMEDIATE`
(default 1) controls the send-after-commit step.

## The webhook URL is a secret

Anyone with it can post to the channel. It is stored only in the database, is write-only in the API
(the screen shows the host and the last 6 characters), and must never be committed to the repository.
If it leaks, delete the webhook in Discord/Slack, create a new one and replace the channel here.
