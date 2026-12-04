# Attachment retention

Stored attachment files are deleted automatically once the request they belong to has been
closed for longer than the retention period (default 90 days, 1 to 3650, edited by a DataSoft
Administrator in the workflow settings next to the reopen window).

## What is purged
- Only attachments of requests whose status is CLOSED and whose `closed_at` is older than the
  retention period. Reopened or open requests are never purged.
- The stored file is deleted; the database row stays with `purged_at` set. Downloads then return
  HTTP 410 and the UI shows "Deleted after retention period".

## Audit record
Each purge appends an `ATTACHMENT_PURGED` record to the bank's hash-chained audit log with the
attachment id, request id and reference, original file name, SHA-256 of the deleted bytes, size,
content type, closure time, retention days and purge time. The actor is the inactive
`system-retention` user. No file content is logged.

## Running it
```
node scripts/dev.mjs purge-attachments --dry-run
node scripts/dev.mjs purge-attachments
```
The job is idempotent and safe to run repeatedly.

## Automatic runs in development

`node scripts/dev.mjs` runs the purge two minutes after start and then every 24 hours while the
app is running. On a server that is not started through the launcher, schedule it as below.

## Windows Task Scheduler (daily at 02:30)
```
schtasks /Create /SC DAILY /ST 02:30 /TN "DataSoft Attachment Retention" ^
  /TR "cmd /c cd /d D:\Spl2_prototype && node scripts\dev.mjs purge-attachments"
```
