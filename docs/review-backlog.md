# Review backlog (non-blocking findings)

Recorded by agent-runner (or the orchestrator) when a task PASSed with follow-ups. Prototype policy: only blocking defects fail a review; these are for a later hardening pass.

## P2-T1 — 2026-11-14
- [ ] Masking tests are spread across three modules; consolidate older cases into the table-driven module.
- [ ] Masking is heuristic (proximity rule for OTP/PIN, digit-run rule for cards). Re-evaluate with the P5 masking work (E-11..E-15) and add human mask review (E-13).

## P2-T2 — 2026-11-14
- [ ] [follow-up] services/api/domains/issues/api.py:115: Draft PATCH validates `version` before checking whether the actor can edit the draft. An invalid version on a non-editable issue returns 400 instead of the requested 403. Check edit permission and state first.
- [ ] [follow-up] services/api/domains/issues/workflow.py:243: Failed verification clears `actual_delivery_at`; reopening does the same. The delivery event retains the timestamp, but the issue detail then shows “Not delivered.” Show the prior delivery clearly in the UI.
- [ ] [follow-up] services/api/tests/test_p2_t2_workflow.py:304: Event access is tested for immutability, but not for cross-bank reads. Add a negative GET test for the event endpoint.

## P3-T2 — 2026-11-14
- [ ] [follow-up] Verification reminders are keyed by calendar day, so an issue past the threshold can generate a reminder every day rather than once per configured reminder period.
- [ ] [follow-up] If an email send takes longer than the worker lease, another worker can claim and send the same message. The fixed Message-ID may help downstream deduplication, but the worker does not guarantee it.
- [ ] [follow-up] Tests cover delivery, rollback, retries, reminders, and personal API access, but do not directly check notification recipients for the other required workflow events.

## P3-T1 — 2026-11-14
- [ ] [follow-up] Attachment content checks inspect only the first 8 KB of text files; later binary content can pass validation.
- [ ] [follow-up] The task board can change status, but it has no controls to edit assignee or Git links after task creation.
- [ ] [follow-up] New tests cover two-bank access for comments and attachments, but do not directly test cross-bank task creation or every internal-note response path.

## P4-T1 — 2026-11-14
- [ ] [follow-up] CSV formula-injection guard only checks = + - @; it should also cover leading tab and carriage-return characters.
- [ ] [follow-up] detailed_rows reads issue.created_by.account.full_name directly; a creator with no account profile would raise a 500. This is unlikely for normal data.
- [ ] [follow-up] Summary and dashboard counts use per-status queries and Python loops. This is fine for a prototype but won't scale to large datasets.
- [ ] [follow-up] Recurring-link validation is duplicated in the serializer and in services._validate_links. Consolidating it would avoid the two copies drifting apart.
- [ ] [follow-up] The reports window filters on created_at only. Issues submitted or closed in the window but created earlier are excluded. This is acceptable under the spec's default.

## P4-T2 — 2026-11-14
- [ ] [follow-up] I reviewed the diff and key files but did not run the app in a browser or run the test suites. The gate results you supplied are the only test evidence.
- [ ] [follow-up] The new Issue serializer fields (names, references, organization) sit behind the existing tenant-scoped `visible_rows`. The new `organization`, `assignee` and `overdue` filters are applied after tenant scoping, so they can only narrow results. I found no cross-bank exposure.
- [ ] [follow-up] `IssueEventSerializer.get_assignee_name` runs a separate `User` query for each assignment event. This is an N+1 query pattern. Prefetch the assignees or cache them in the serializer context.
- [ ] [follow-up] `dashboard_counts` builds `by_bank` by looping over every issue row in Python. Replace it with a `values().annotate(Count())` aggregate. It only runs for DataSoft staff.
- [ ] [follow-up] `redirectFor` is UX-only. Django still enforces permissions, which is correct. Extend its unit tests to cover mixed-role edge cases, such as a user who is both Support Agent and Issue Officer.
- [ ] [follow-up] The `WorkflowActions.tsx` handlers are long single lines, which goes against the readability bar in the task. Reformat them.

## P4-T2b — 2026-11-14
- [ ] resetSession now calls setQueryData(ME_KEY, user) and then removeQueries for every key whose first element isn't 'auth'. A mounted ME observer therefore receives the new user, and logout sets null. This fixes defect 1.
- [ ] hasErrors now counts only truthy messages, and set() deletes the key instead of writing undefined. Together these fix the premature banner (defect 2).
- [ ] The new tests are real: session.observers.test.ts subscribes a QueryObserver before the reset and checks the cache is pruned. draftForm.errors.test.ts checks that `{ title: undefined }` is not an error. Both are in new files, and no existing tests were edited.
- [ ] I did not re-run the gates. The prompt reports validate-repo, makemigrations, check-contract, lint and test all exit 0.
- [ ] [follow-up] removeQueries keeps every query under the 'auth' key prefix, not just ME_KEY. If other auth-scoped queries are added later, they will survive a user switch. Match the full ME_KEY instead.
- [ ] [follow-up] I did not confirm in the diff that the banner is hidden until a save/submit attempt. Only hasErrors and set() changed; whether the banner is gated on an attempt flag is unverified.

## P7-T1 — 2026-11-21
- [ ] [follow-up] Custom regex validation blocks invalid syntax, long patterns, and one nested-quantifier form, but other potentially expensive expressions may still be accepted. Consider stronger regex restrictions or a timeout.
- [ ] [follow-up] Tests cover tenant isolation for original issue text and masking before attachment NLP, but do not directly verify cross-tenant attachment downloads or audit-chain verification.

## P7-T5 — 2026-11-21
- [ ] [follow-up] Topic clustering falls back to keyword groups when no current-version vectors exist, and those groups can contain only two issues. P7-T5 specifies vector proposals only for at least 20 eligible requests and clusters of at least three; consider skipping proposals until those conditions are met.
- [ ] [follow-up] The new tests cover tenant-scoped label examples and search results, but do not directly verify cross-bank topic-cluster isolation, masking on draft edits/submission, or stale-job handling.
- [ ] [follow-up] The evaluation command compares lexical, dense, and RRF rankings on synthetic fixture records, but does not exercise the production candidate retrieval path or its minimum-relevance gate.

## P7-T6 — 2026-11-21
- [ ] [follow-up] The normalization test checks that lexical HitRate@5 does not regress on a single sample, but both normalized and baseline scores are already 1.0; it does not demonstrate a normalization benefit or exercise ranking with the fake embedder required by the task plan.
- [ ] [follow-up] Local GTE checkpoints enable `trust_remote_code`, which executes checkpoint-provided code. Keep this restricted to trusted local checkpoints and document that trust assumption.

## P7-T2 — 2026-11-21
- [ ] [follow-up] The deployed-version form asks admins to enter a client organization ID manually; an organization selector would reduce entry errors.
- [ ] [follow-up] Response due dates use the timestamp’s direct `.date()` value, while report dates use local time. Near-midnight submissions could display a due date one day off from the portal’s local date.
- [ ] [follow-up] The new tests cover bank isolation and a configured overdue period, but do not cover support-agent read access to cross-bank deployment history or the exact due-date boundary.

## P7-T3 — 2026-11-22
- [ ] [follow-up] Existing attachment rows with legacy status "unscanned" become non-downloadable (HTTP 423) because the download check requires CLEAN. Migration 0002 only changes the field default and does not backfill or rescan old rows.
- [ ] [follow-up] The scanner only checks for the EICAR signature. The plan's "type/size check" is covered by the existing checked_file validation, and the scanner is a plain function rather than a configurable plug-in point.
- [ ] [follow-up] Text attachments are read in full and decoded as UTF-8 after the scan. A non-UTF-8 .txt/.csv/.log file would raise a 500 on upload. The attachment record would already exist at that point with status CLEAN, but its stored file would not have been redacted.
- [ ] [follow-up] REJECTED files still persist in storage and in the attachment list (visible with status REJECTED). Only download is blocked. Consider purging them or hiding them from non-owners.
- [ ] [follow-up] Comments are masked with mask_sensitive and stored in event details. They are shown to everyone who can see the issue timeline, with no separate per-role comment visibility. This matches the existing event visibility rules.
- [ ] [follow-up] The tests cover comment storage, masking, EICAR rejection, clean download and cross-tenant download denial. There is no test that every workflow action accepts a comment, and none for a 423 response on a rejected file.

## P7-T4 — 2026-11-22
- [ ] [follow-up] Bangla tests rely on the existing seed fixture and a few hand-made cases. A larger Bangla/mixed fixture with graded relevance would give stronger evidence.
- [ ] [follow-up] The 360px layout fixes are CSS-only and have no automated check. They need a manual viewport check.
- [ ] [follow-up] Field errors set both role=alert and aria-live=polite, which is redundant. Screen readers may announce them twice.

## P7-T3b — 2026-11-22
- [ ] [follow-up] Bank-side listing hides REJECTED attachments from every bank user, including the uploader. The spec says to hide them from other client users, so the uploader may not see their own rejection status.
- [ ] [follow-up] A text upload's stored bytes are the safe_original_text version, but `size` is len(contents) of that stored version. The `size` can therefore differ from the originally uploaded size. This is harmless.
- [ ] [follow-up] The legacy-rescan migration treats an attachment whose file is missing or unreadable as REJECTED. That is the safe default, but it is irreversible: the reverse operation is a noop and rejected content is deleted.
- [ ] [follow-up] The download view for text files calls `attachment.file.open("rb").read()` without closing the handle. This was already present before this change.
- [ ] [follow-up] The ML embedding failure is silently swallowed with a bare `except Exception`. Logging it would help.

## P7-T3b — 2026-11-22
- [ ] [follow-up] Bank-side listing hides REJECTED attachments from every bank user, including the uploader. The spec says to hide them from other client users, so the uploader may not see their own rejection status.
- [ ] [follow-up] A text upload's stored bytes are the safe_original_text version, but `size` is len(contents) of that stored version. The `size` can therefore differ from the originally uploaded size. This is harmless.
- [ ] [follow-up] The legacy-rescan migration treats an attachment whose file is missing or unreadable as REJECTED. That is the safe default, but it is irreversible: the reverse operation is a noop and rejected content is deleted.
- [ ] [follow-up] The download view for text files calls `attachment.file.open("rb").read()` without closing the handle. This was already present before this change.
- [ ] [follow-up] The ML embedding failure is silently swallowed with a bare `except Exception`. Logging it would help.

## P7-T7 — 2026-11-22
- [ ] [follow-up] Label filter dropdown in IssueListPage is built from an unfiltered fetch of all issues (useIssues({}, staff)), which is inefficient and only offers labels already present in the loaded list. Use the labels endpoint instead.
- [ ] [follow-up] Recurring-request selector lists all CLOSED issues and filters client-side. The server's recurring_of validation is the authority, so this is not a leak, but the list could be narrowed server-side.
- [ ] [follow-up] The audit verify result is shown as raw JSON, and topic representatives as a raw JSON dump, in the intelligence admin page. Both would be better as formatted views.
- [ ] [follow-up] The 'Add as label' action runs two sequential calls (create label, then accept topic) with no rollback. If the second call fails, the label exists but the topic stays 'proposed'.
- [ ] [follow-up] Show original reveals the unmasked text in the page, and the backend audits each view. The UI could add a confirmation step or hide the text again.
- [ ] [follow-up] Backend tests for acceptance_criteria masking, the label filter and cross-tenant scoping exist in test_p7_t7_issue_metadata.py. Adding UI component tests for the new admin page and the Show original button would be worthwhile.

## P7-T8 — 2026-11-22
- [ ] [follow-up] TRANSACTION_REFERENCE protection in mask_sensitive shields the text after 'txn id', 'order no' and similar from card, account and phone masking. A phone or card number written right after those words would stay unmasked. Limit the protected token to a non-numeric-only or short reference pattern.
- [ ] [follow-up] The reference placeholder markers (__TRANSACTION_REFERENCE_n__) are restored by plain string replace. User text that contains a literal marker could be substituted. This is very low impact, but use a collision-free sentinel.
- [ ] [follow-up] evaluate_search label scoring reads Label.objects across all tenants and uses threshold 0.0. This is an offline management command on synthetic data, so there is no endpoint leak. It does not truly measure per-tenant label behavior or abstention, so add tenant-scoped labels and a real threshold later.
- [ ] [follow-up] When no local embedder is available, the dense and hybrid configurations are skipped and listed under skipped_configurations. This is correct, but the command prints a full JSON manifest that includes local paths.
- [ ] [follow-up] NID_KEYWORDS repeats the same Bangla alternative twice. Remove the duplicate.
- [ ] [follow-up] NID masking only applies when a keyword appears within 80 characters. A bare Bangla-digit NID with no keyword is not masked. This is a deliberate precision tradeoff, so document it.

## P7-T10 — 2026-11-22
- [ ] [follow-up] For Support Agents the label options come from the currently filtered list (`issues.data`). After selecting a label, the options shrink to that label only, so the user must clear the filter to switch labels. The orchestrator note allowed this approach.
- [ ] [follow-up] addTopicLabelRetrySafe finds an existing label by name only. If the admin has an unrelated label with the same name, the topic is accepted without creating a new label. This is a minor edge case.
- [ ] [follow-up] The partial-state flag for topic labels is kept in sessionStorage under a single key. It tracks one topic at a time and is not tenant-scoped, which is harmless here because only DataSoft Admin sees this page.
- [ ] [follow-up] The audit summary parsing relies on guessed backend field names such as first_invalid_record_id and first_invalid_record_time. If the backend omits them, the UI shows 'ID not provided'. This degrades gracefully.

## P7-T9 — 2026-11-22
- [ ] No blocking defects found. All five gates exit 0. Both orchestrator-noted fixes are in place: seed_synthetic.py uses distinct values (account 123456789012 is masked, Txn ID 778899001122 is the lookalike), and compare_features always sets status OK on ran configurations and SKIPPED with a reason otherwise. Tenant scoping holds: candidates are grouped per organization and cross_bank_candidates is reported. The review was static, so the Python tests were not run by me.
- [ ] [follow-up] compare_features.py:189-213: the ranking block is convoluted. Dense and hybrid are built and then overwritten when embedder is None, and the SKIPPED branch at 203-206 is dead code.
- [ ] [follow-up] compare_features.py:81 calls self._load_embedder(...), which wraps the module-level function. This is redundant indirection only.
- [ ] [follow-up] The masking comparison in compare_features detects categories by marker substring in the stored description. It measures the seeded text, not a live mask_sensitive pass, so it can miss regressions that differ from what was stored.
- [ ] [follow-up] The sentinel in mask_sensitive now uses the invisible U+2063 character plus a nonce. If an input contains stray U+2063 characters the behavior is untested.
- [ ] [follow-up] Test coverage still relies on the seed-time lookalike (Txn ID 123456789012 in the masking tests), and there is no test for the cross-tenant ranking boundary in compare_features beyond the reported counter.

## P3-T3 — 2026-11-22
- [ ] [follow-up] The temporary password is stored in plaintext in the OutboxMessage payload (body and html) until the message is sent or deleted. It is needed for delivery, but consider purging the payload after a successful send.
- [ ] [follow-up] Password reset and forgot-password are throttled per scope (the default is per IP), but there is no per-email throttle. Add a per-email limit to guard against reset-email flooding.
- [ ] [follow-up] The reset token is in the URL query string. A link in a URL can leak through referrers or logs, so consider a fragment or POST-only flow.
- [ ] [follow-up] The contact_email_placeholder flag is stored but only set explicitly. It is not recomputed if contact_email is later blanked through other paths.
- [ ] [follow-up] `_send_temporary_credential` deletes pending and failed outbox rows with filters on the user's own keys. This is safe, but the idempotent get_or_create means a re-created key could silently skip.
- [ ] [follow-up] The test for the configured-email path is now inside override_settings, but it does not assert that no console fallback occurs after the worker runs.

## P7-T11 — 2026-11-22
- [ ] [follow-up] Review was a light pass: gates (validate-repo, makemigrations check, check-contract, lint, test) all exit 0, and I only skimmed the progress.py diff and the changed management commands. I did not read each command's changes line by line.
- [ ] [follow-up] The runner self-test (test_agent_runner_self_test_checks_crlf_warning_filter) is no longer in services/api/tests/test_p7_t11_progress.py, and nothing in the file references agent-runner or crlf. The remaining tests are the progress, backfill warning and seed-local backfill tests.
- [ ] [follow-up] ProgressReporter.warning duplicates the body of _log, apart from the logger level. It could share one helper. This is style only.
- [ ] [follow-up] ProgressReporter opens its log file in __init__ and closes it only in finish(). If a command fails mid-run the file handle stays open until the process exits. This is minor.

## P3-T3b — 2026-11-22
- [ ] [follow-up] When email delivery is not configured, the console-fallback reset link still puts the token in the query string (`?uid=..&token=..#token=..`). This is intended for local use only, but the secret reaches server logs and referrers in that mode.
- [ ] [follow-up] ResetEmailThrottle uses the default cache. With a per-process LocMemCache the limit is not shared across workers, so production needs a shared cache for it to hold.
- [ ] [follow-up] The outbox scrub only redacts `body` and `html` keys. Any other payload key that carries secrets would be left in place.
- [ ] [follow-up] `_send_temporary_credential` now emails a one-time link instead of the password and discards `temporary`. I did not confirm that completing the reset clears any must-change-password flag.
- [ ] [follow-up] CompletePasswordResetPage reads the URL with `window.location` rather than the router. This works, but the page has no component-level test for the history-stripping effect.

## P7-T12 — 2026-11-22
- [ ] [follow-up] seed_synthetic._corpus reads seed/synthetic_corpus relative to Path.cwd(), so running the command from a directory other than the repo root raises CommandError. Resolve the path from the file location or settings.BASE_DIR.
- [ ] [follow-up] Tenant assignment uses sum of the group's UTF-8 bytes modulo 2. Groups can end up unevenly split between the two banks, and a single bank could receive nearly all groups on a small corpus. Use a stable hash instead.
- [ ] [follow-up] The _manifest and _generate methods each reload and shuffle the corpus independently. They stay consistent only because the seed is the same. Share the shuffled corpus to avoid drift.
- [ ] [follow-up] In compare_features, the hard-negative false-positive rate counts any hard negative in the top 5. Hard negatives belonging to a different group than the query are included, so the metric is coarse.
- [ ] [follow-up] Masking 'detected' is computed from SENSITIVE markers in the description. It does not exercise the real masking function, so the per-type precision and recall are only as meaningful as that proxy.

## P7-T13 — 2026-11-23
- [ ] [follow-up] Dataset-mismatch check in seed_synthetic only compares synthetic_key patterns, so re-running with a different --corpus and the same seed and count silently reuses the existing dataset. The manifest is then built from the new corpus kind and may not match the stored rows. Consider storing the corpus kind in the key or manifest and refusing a mismatch.
- [ ] [follow-up] The `request.get("request_type", "bug")` default in _corpus silently labels any untyped record as bug. A malformed corpus file would be mislabelled rather than rejected.
- [ ] [follow-up] When the corpus has no sensitive_cases (for example `--corpus everyday` if the files lack them), the masking evidence is skipped silently. The report does not say masking was not exercised.
- [ ] No blocking defects found: there are no tenant or permission changes, request_type uses valid uppercase RequestType values, no migration is needed, scope is limited to seeding and the compare_features breakdown, and the new tests are in a new file. I reviewed the diff, the corpus format and the test names. I did not run the tests, and relied on the supplied gate results (all exit 0).

## P7-T14 — 2026-11-23
- [ ] [follow-up] _compare ranks candidates from every issue in `issues`, but vectors are encoded only for manifest `records`. If `issues` ever holds an issue that isn't in the manifest, `vectors_by_issue[ordered[idx].pk]` raises KeyError. This is unlikely if `issues` is built from the records. Consider encoding over `issues.values()`.
- [ ] [follow-up] Tests are shallow. They check the argparse default and a mocked batch encode. No test confirms that dense rankings and metrics are identical to the old per-query encoding. No test runs seed_synthetic end-to-end at 790 records or exercises the new 2000 cap.
- [ ] [follow-up] The `--count` cap was raised from 500 to 2000, but the corpus is 790 records. A count above the corpus size may be handled by the existing generator code, and no test covers it.
- [ ] [follow-up] Every passage and query text is encoded in one embedder.encode call. At 790 records that is about 1580 inputs, which may use a lot of memory. Batching would be safer.

## P7-T15 — 2026-11-23
- [ ] [follow-up] Non-Luhn 13-19 digit runs are no longer masked unless a 'card' keyword precedes them. This is the intended trade-off from the task, but a mistyped card number with no keyword will leak into the NLP text.
- [ ] [follow-up] The reference-protection marker code is duplicated between mask_sensitive and safe_original_text. It could be factored into one helper.
- [ ] [follow-up] The OTP_DIGITS lookbehinds skip digit runs like `1,2345` and `12.3456` that follow a digit and a separator, so an OTP written in that grouped form would be missed.
- [ ] No tenant, permission or workflow changes in the diff. The change is limited to masking in services.py plus a new test file, and all gates exited 0.

## P7-T16 — 2026-11-23
- [ ] [follow-up] The cache is `lru_cache(maxsize=1)` with no lock. If several first requests arrive at once while the model is not yet loaded, the model could be built more than once. This only happens if startup preloading failed. The preload at startup normally avoids it.
- [ ] [follow-up] A failed startup load is not cached, so every later /internal/embed call retries the slow load. If the model is missing, the API's 1.5 s timeout will keep firing. Consider caching the failure for a while.
- [ ] [follow-up] The tests use a fake SentenceTransformer, so real model loading time is not exercised. They do cover one construction across three calls, and that startup loads nothing when the model is disabled.

## P8-T1 — 2026-11-23
- [ ] [follow-up] TaskBoard.tsx and TasksPage.tsx still have very long JSX lines. The acceptance criteria asked for no 300-character JSX lines.
- [ ] [follow-up] Dropping a card on its own column still sends a redundant PATCH with the same status. Skip the call when the status is unchanged.
- [ ] [follow-up] The whole card wrapper is draggable, including the notes and editor inputs. Selecting text in them may start a drag. Limit dragging to a handle or the card header.
- [ ] [follow-up] The task-column class has no drop-target highlight tied to the column being hovered. Only a generic can-drop class is applied while dragging.
- [ ] [follow-up] rollbackTaskMove ignores its first argument and just returns the previous list. This is fine, but the helper is trivial and its test coverage is weak.

## P8-T2 — 2026-11-23
- [ ] [follow-up] Audit list endpoint recomputes verify_chain for every bank twice per request (once for `results`, once for the `organizations` list), which will be slow on large chains.
- [ ] [follow-up] The list is capped at 500 rows with no pagination, so large logs are truncated in the UI. The CSV export is unbounded and builds the whole response in memory.
- [ ] [follow-up] AuditRecordListView and AuditRecordDetailView duplicate the record serialization dict. Detail view serves any record, which is fine because it is admin-only.
- [ ] [follow-up] The 'ordering' query parameter used in the test is ignored by the view, so that test does not exercise ordering.
- [ ] [follow-up] The 'Export CSV' link is a plain anchor with query-string filters. It is backed by a real endpoint, but it does not surface errors (for example, a 400 on a bad date).
- [ ] [follow-up] Tests do not cover tamper detection (an invalid chain showing valid=false) or invalid date filters.

## P9-T1 — 2026-11-23
- [ ] [follow-up] normalise_lexical maps all-tied or single-candidate lexical scores to 0.0. With SEARCH_MIN_RELEVANCE=0, a lone lexical match is still returned but its displayed score is 0. A lexical-only fallback, where alpha is 0 because ML is offline, can therefore show a score of 0 for a genuine match. Consider mapping ties to 1.0 when the raw score is positive.
- [ ] [follow-up] Dense scores are (cosine+1)/2, so the fused score scale differs from the old RRF scale. Any deployment that tuned SEARCH_MIN_RELEVANCE against RRF values needs retuning.
- [ ] [follow-up] The alpha sweep in compare_features is selected on the tune half of a sha256 parity split and reported on the holdout half. The split is deterministic, but both halves come from the same synthetic set, so there is no external validation.
- [ ] [follow-up] Tenant scoping, the query paths and the DB writes are untouched. The diff only changes scoring, so there are no tenant, permission or workflow regressions. All five gates passed.

## P8-T3 — 2026-11-24
- [ ] [follow-up] Color writes are not audited. Product, label and display-color changes don't write AuditRecord rows. Colors are cosmetic, so this isn't blocking.
- [ ] [follow-up] DisplayColorDetailView.put returns DisplayColorsView().get(request) by instantiating the view directly. It works, but it's brittle.
- [ ] [follow-up] The product PATCH has a redundant is_datasoft_admin check on top of ADMIN_PERMISSIONS. This is harmless.
- [ ] [follow-up] Colors are global rather than per bank. This matches the task, and GET /display-colors/ exposes only IDs, keys and hex colors with no tenant data. Product and label IDs are enumerable by any authenticated user, which is low risk.
- [ ] [follow-up] I checked the diff, the tests and the permission checks only. I did not re-run the test suite and I did not read the frontend files. The five gates you listed all reported exit 0.

## P8-T5 — 2026-11-29
- [ ] [follow-up] P8-T5 performance remains unverified. The five supplied gates report exit 0, but no timing is supplied for the 790-request dataset. analytics_rows loads all matching issues created through the end date and traverses their event histories in Python.
- [ ] [follow-up] The new tests cover the foreign-bank filter and omission of staff-only sections. They leave the aging WIP 85th-percentile flag, response and resolution p90 and averages, and the selected-bank filter for staff without direct assertions.
- [ ] [follow-up] AnalyticsView accepts arbitrarily long valid date ranges, and analytics_rows emits a cumulative-flow row for every day through the snapshot date. A very long historical range can produce an oversized response.
- [ ] [follow-up] The supplied evidence omits learning.md and the generated OpenAPI diffs. Those files and the live Git status could not be independently checked.

## P8-T4 — 2026-11-29
- [ ] [follow-up] The board tests exercise grouping and the hard-coded transition table. They do not exercise drag-and-drop, the keyboard selector, or whether each offered move opens the correct workflow form or calls the correct endpoint. Add integration coverage for those paths and the filter values accepted by the API.
- [ ] [follow-up] Disabled board columns show the same generic message for every invalid move. Explain why the request cannot move from its current status to that destination.
- [ ] [follow-up] The stages admin page leaves the down button enabled for the last stage. Clicking it sends a PATCH that leaves the ordering unchanged. Disable the button at the end of the group and cover reordering through the API.
- [ ] [follow-up] Stage names are stored verbatim and copied into audit payloads. Apply the repository's sensitive-text masking before persisting either copy.
- [ ] [follow-up] The review used the supplied diff, status output, requirements, implementation excerpt, security invariants, and five reported exit-zero gates. Local process startup failed, so I could not read learning.md, independently verify the working tree, or rerun the gates.

## P9-T3 — 2026-12-01
- [ ] [follow-up] Acceptance test coverage is largely missing. The new tests cover only the href and target/rel helpers, the 403/404 message mapping and the Escape key check. Nothing tests that clicking the reference opens the dialog with fetched details, that X, Escape or backdrop close it, that focus returns, or that the error state renders. @testing-library and jsdom are not installed (learning.md section 5) and package.json is outside the task allow list. Per learning.md section 8, click through the dialog in a real browser as DataSoft staff on the detail page and as an Issue Officer on the draft page.
- [ ] [follow-up] 'The last few comments' are not shown. IssueSerializer appears to expose events but no comments field, so the acceptance condition 'if the detail payload provides them' does not apply as far as the inspected serializer shows. Confirm this is the intended outcome.
- [ ] [follow-up] IssueDetailPage.tsx DuplicateReview: review.error is shared across rows. A failed Confirm or Dismiss on one candidate still appears inside the preview dialog opened later for another candidate. Call review.reset() when opening or closing the preview.
- [ ] [follow-up] IssueDetailPage.tsx DuplicateReview: after a successful decision, the dialog closes through setPreviewIssueId(null) rather than the dialog's close(), so focus is not restored and falls to the document body.
- [ ] [follow-up] IssuePreviewDialog.tsx PreviewDetails: the module name is looked up from /api/products/, which lists only active products. A request on a deactivated product shows '—' for the module, and so does the dialog while products are still loading.
- [ ] [follow-up] IssuePreviewDialog.tsx usePreviewIssue: if a background refetch fails (for example, access is lost), TanStack Query keeps the cached data, so the old details render alongside the error. Render the details only when !issue.isError.
- [ ] [follow-up] IssuePreviewDialog.tsx: page scrolling and background content are not locked or marked inert while the modal is open. A drag that starts inside the dialog and ends on the backdrop may also close it.
- [ ] [follow-up] previewRequestHref and previewLinkTarget are exported from a component file alongside the component. Move them to previewDialog.logic.ts to match the existing pure-logic pattern.

## P9-T2 — 2026-12-01
- [ ] No blocking defects found in static review. Rerank candidates come only from the caller's already-scoped queryset. Query and candidate text are masked in Django and again in ML. /internal/rerank requires the service token. The blend is beta*rerank + (1-beta)*fused. The 5-result cap and output shape are unchanged, rerank errors fall back to fused order, and there are no migrations, state changes or UI changes. I did not rerun the gates (relied on the reported EXIT 0) and did not load the real model.
- [ ] [follow-up] The CrossEncoder constructor arguments (activation_fn, model_kwargs={'local_files_only': True}) are only tested against fake torch and sentence_transformers modules. I could not check them against the locked sentence-transformers 6.3.0. Smoke-test once with the real checkpoint: POST /internal/rerank and compare_features --rerank. If the constructor raised, the endpoint would return 503 and Django would silently keep fused order.
- [ ] [follow-up] local_files_only is passed only inside model_kwargs, not as the CrossEncoder constructor argument. The local directory path should prevent downloads, but passing local_files_only=True directly would make the no-download guarantee explicit for config and tokenizer loading too.
- [ ] [follow-up] scripts/dev.mjs does not set ML_RERANKER_ENABLED=1 (it is outside this task's allow list), so reranking stays off in the normal local run unless the variable is set in the environment. It also needs the ML 'model' extra installed.
- [ ] [follow-up] The 2.5s timeout may be exceeded on CPU by the first lazy model load or by 20 long candidate descriptions, which silently falls back to fused order. Check latency in the running app; consider truncating candidate text, warming the model, or logging fallbacks.
- [ ] [follow-up] The orchestrator note said not to apply Sigmoid explicitly and to remove the torch import. _rerank_sweep is fixed, but reranker.py and compare_features._load_reranker still import torch and pass activation_fn=Sigmoid(), and the new tests require it. This sets the activation rather than applying it twice, so scores are not affected.
- [ ] [follow-up] When SEARCH_MIN_RELEVANCE > 0 and the reranked head is filtered out, un-reranked tail candidates (positions beyond top_k) can still appear using their fused scores, which are not comparable with blended scores. The default minimum is 0.
- [ ] [follow-up] compare_features --rerank reports an empty or zero result rather than SKIPPED when there is no embedder (fusion_samples is empty). It also reports SKIPPED if --embedder-path points directly at the e5 checkpoint folder, because the reranker is looked up as a subfolder of that path. A missing library is reported as 'checkpoint unavailable'.
- [ ] [follow-up] compare_features hardcodes top-20 and does not follow SEARCH_RERANK_TOP_K. The command is not tested end to end with --rerank, including --rerank-betas parsing.
- [ ] [follow-up] Test gaps: the two-organization test passes a queryset already filtered to one organization, so it does not exercise the API's scoping. There is no test that Django masks sensitive values before calling _ml_rerank, or for an invalid SEARCH_RERANK_BETA through candidate_suggestions.

## P10-T1 — 2026-12-01
- [ ] [follow-up] services/api/domains/issues/management/commands/seed_synthetic.py (_reset, about line 515) does not delete SatisfactionRating rows before deleting synthetic issues. SatisfactionRating.issue is PROTECT, so once any synthetic VERIFIED/CLOSED request is rated, the reset should fail with ProtectedError and roll back. This was found by reading the code and not run. It affects only the dev/demo command and loses no data. This is the delete-path pitfall in learning.md, and the file is outside the task allow-list.
- [ ] [follow-up] apps/web/src/features/issues/IssueDetailPage.tsx: the star radio group's arrow keys change the selected score but do not move focus. Repeated arrow presses from the same button therefore stick at one value. There is also no roving tabindex. Tab plus Enter/Space still works.
- [ ] [follow-up] IssueDetailPage.tsx: SatisfactionCard is not keyed by row.id (DuplicateReview is). An unsent score, comment or submit error can carry over to another request when navigating between cached requests, so a rating could be submitted with a stale draft. Add key={row.id}.
- [ ] [follow-up] IssueDetailPage.tsx: any error from the rating GET, including 500 or a network failure, is shown to bank users as 'No rating submitted yet'. DataSoft staff viewing an unrated request see only the 'How did we do?' heading with no empty-state text.
- [ ] [follow-up] AnalyticsPage.tsx: the satisfaction panel ignores the date, product and type filters (only the bank filter applies) and does not say it is all-time. The panel also renders only when the main analytics query has data. The distribution bars use hardcoded colours, and the long single-line JSX is hard to read.
- [ ] [follow-up] services/api/tests/test_p10_t1_feedback.py gaps: no test for score 0, for the summary organization filter, for a bank user passing another bank's organization to /summary/ (the code ignores it correctly), for Issue Verifier submission, for Support Agent read access, or for recent_comments content and tenant scoping. The summary test also does not assert that its two POSTs succeeded, although the counts imply it.
- [ ] [follow-up] services/api/domains/feedback/services.py: PermissionDenied is already imported at module level but is re-imported inside create_rating twice. Remove the redundant local imports.

## P10-T3 — 2026-12-01
- [ ] [follow-up] services/api/domains/macros/api.py (render): {{status}} renders the raw enum code, for example IN_PROGRESS, and {{product}} or {{reference}} render as an empty string when unset. The inserted text can end up in a client-visible comment, so use get_status_display() or a readable label.
- [ ] [follow-up] services/api/domains/macros/api.py (create and patch): mask_sensitive is applied to the template body only, not to name or category. Those are staff-only fields, but shared ones are visible to all staff.
- [ ] [follow-up] apps/web/src/features/issues/IssueCollaboration.tsx (insertTemplate): a render still in flight is appended to whatever the composer holds when it resolves. Navigating to another request in that window could put one bank's reference or title into another request's draft, if CommentsPanel stays mounted. Nothing auto-posts. Key the panel by issue id or discard stale responses.
- [ ] [follow-up] apps/web/src/features/issues/IssueCollaboration.tsx (template picker): there is no loading or 'no matching templates' state. Every template shows as an always-visible button rather than a collapsible menu, which grows long as templates are added. role="list" is set on a container whose children are buttons, not list items.
- [ ] [follow-up] apps/web/src/app/Shell.tsx and nav.ts: /templates is not in navFor, so the top bar shows the generic 'Service portal' title on that page. Check that NavIcon has an icon for 'Reply templates'.
- [ ] [follow-up] apps/web/src/features/macros/TemplatesPage.tsx: delete has no confirmation. A delete error appears inside the create/edit form, away from the button clicked. Deleting the template being edited leaves the form in edit mode, so the next save returns 404.
- [ ] [follow-up] services/api/tests/test_p10_t3_macros.py: missing cases are a draft issue returning 404 on render, another staff member getting 404 on render, patch or delete of a private template, anonymous or must-change-password access, length limits after masking, and audit records for update and delete. No frontend unit test covers template filtering or insertion.
- [ ] [follow-up] services/api/domains/macros/api.py: models_q_shared_or_owner imports Q inside the function and should be a module-level import. require_staff is called a second time inside the transactions only to get the organization.
- [ ] [follow-up] UI: this read-only review did not click through the template picker or /templates in a browser. Per learning.md section 8, verify both as Support Agent and DataSoft Admin, including at 360px width, and confirm bank users see neither.

## P10-T4 — 2026-12-01
- [ ] [follow-up] Rebase check: settings.py and urls.py each add only the sla line and keep the feedback and macros lines. No blocking defect found in the SLA code. Gates were taken as reported (all exit 0) and not re-run in this read-only review.
- [ ] [follow-up] services/api/domains/sla/api.py (SlaPolicyDetailView.put/patch): update does not catch IntegrityError, unlike create. A PUT that omits `organization` on a bank policy is uniqueness-checked against the default (None) rather than the stored bank, so it returns a false 'already exists' 400 when a default exists for that priority. A concurrent duplicate update would return 500.
- [ ] [follow-up] apps/web/src/features/tenants/AdminFrame.tsx has no 'SLA policies' entry in SECTIONS. The page is reachable only through the extra top-nav item added in nav.ts. AdminFrame is outside this task's allowed paths.
- [ ] [follow-up] sla_scan is only documented as 'run periodically' (domains/sla/README.md). Nothing in scripts/dev.mjs or the worker schedules it, so alerts appear only when someone runs it by hand.
- [ ] [follow-up] sla_scan makes several queries per open issue (policy lookup, events, comments, staff check per author, recipients) with no prefetching. The summary endpoint also computes every issue in Python on each dashboard load.
- [ ] [follow-up] clock.py: resolution stops at the first delivery and stays completed after a failed verification or a reopen. This matches the acceptance wording, but reworked requests then show no running resolution clock or alerts. For VERIFIED or CLOSED issues without delivery events, it falls back to updated_at, which later edits can move.
- [ ] [follow-up] UI text differs from the acceptance example: a completed breach shows 'Resolution breached by Xh Ym' rather than 'breached 2h ago'. The dashboard tile gives staff no bank filter and does not show the per-priority breach rate.
- [ ] [follow-up] Test gaps: no test of the summary for an unauthenticated or no-role user, no test that bank users cannot POST, PATCH or DELETE policies (only GET is checked for 403), and no test of audit records for policy changes or of excluding drafts for staff.

## P10-T2 — 2026-12-01
- [ ] [follow-up] Support Agents get no sidebar entry for /admin/announcements: apps/web/src/features/auth/nav.ts adds it only for DATASOFT_ADMIN, while the acceptance criteria ask for a nav entry for DataSoft staff and admin. They can still reach the page through the 'Manage announcements' button on the Dashboard.
- [ ] [follow-up] Audit records for announcement.created and announcement.updated store only announcement_id. Changes to audience, severity, time window or active state cannot be reconstructed from the audit log, and no test checks that these records are written.
- [ ] [follow-up] A very large numeric ?product= value on /api/announcements/ or /api/announcements/active/ passes the isdecimal() check and is likely to cause a 500 at the database. An unknown ?severity= value silently returns an empty list.
- [ ] [follow-up] PATCH in AnnouncementDetailView takes no row lock and has no version check, so concurrent staff edits are last-write-wins.
- [ ] [follow-up] Test gaps: no test for a Support Agent creating, a bank verifier getting 403 on /api/announcements/organizations/, ends_at <= starts_at rejection, or rejection of a DataSoft organization in organization_ids. There are no frontend tests for the dismissal logic, the Dhaka time conversion or the redirectFor exception for /admin/announcements.
- [ ] [follow-up] The product known-issue notice in IssueDraftPage.tsx and the strip item in Announcements.tsx have very long inline style and JSX lines and hard-coded hex colours instead of the existing CSS tokens. The notice is also mis-indented.
