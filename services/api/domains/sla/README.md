# SLA targets

Targets use calendar hours: one hour is 60 elapsed minutes, including nights and weekends.
The migration seeds a shared default for every priority. An active bank policy overrides
the shared policy for the same priority. The clock begins at submission, stops response
time at the first client-visible DataSoft comment or DataSoft status transition, and stops
resolution time at delivery (awaiting client verification). Time between recorded status
transitions into and out of awaiting-bank-information or awaiting-verification is excluded.

Run `uv run --locked --package datasoft-api python services/api/manage.py sla_scan`
periodically to publish idempotent in-app and email notifications for targets that become at
risk or breached. Alert keys include the issue, target, state, and recipient.
