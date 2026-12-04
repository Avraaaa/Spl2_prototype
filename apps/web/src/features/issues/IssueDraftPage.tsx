import { useEffect, useState, type FormEvent, type ReactNode } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../../api/client';
import type { components } from '../../api/generated/schema';
import { errorMessage } from '../auth/hooks';
import { hasRole, type PortalUser } from '../auth/roles';
import { ErrorState, LoadingState } from '../ui/EmptyState';
import { Dropzone } from '../ui/Dropzone';
import { PageHeader } from '../ui/PageHeader';
import { PRIORITY_CODES, priorityLabel, statusLabel, TYPE_CODES, typeLabel } from '../ui/labels';
import {
  blankDraft,
  draftFromIssue,
  FieldError,
  fieldAccessibility,
  hasErrors,
  parseServerErrors,
  requiredFields,
  validateDraft,
  type Draft,
  type DraftErrors,
} from './draftForm';
import { ISSUE_KEY, useIssue, useIssues, useProducts } from './hooks';
import { IssuePreviewDialog } from './IssuePreviewDialog';
import { useActiveAnnouncements } from '../announcements/Announcements';
import {
  ATTACHMENT_ACCEPT,
  attachmentKind,
  formatFileSize,
  uploadAttachment,
  validateAttachment,
} from './attachments';
import { ThumbnailButton } from './ImagePreviewDialog';
import { usePasteImages } from './usePasteImages';
import { DocumentCheckNotice } from './DocumentCheckNotice';
import { useImageCheck } from './useImageCheck';
import { useObjectUrl } from './useObjectUrl';
import './attachments.css';

function PendingIcon({ file }: { file: File }) {
  const isImage = attachmentKind(file.name) === 'image';
  const url = useObjectUrl(isImage ? file : null);
  if (isImage && url) return <ThumbnailButton src={url} name={file.name} />;
  return <span className={`file-icon kind-${attachmentKind(file.name)}`} aria-hidden="true" />;
}

type Issue = components['schemas']['Issue'];
type Product = components['schemas']['Product'];
type Stored = { id: number; version: number };
type QueuedFile = {
  key: string;
  file: File;
  status: 'ready' | 'uploading' | 'uploaded' | 'error';
  validationError?: string;
  error?: string;
  original?: File;
};

function serverError(error: unknown): FieldError {
  const { fields, general } = parseServerErrors(error);
  const message = general || (hasErrors(fields) ? 'Please fix the highlighted fields.' : errorMessage(error));
  return new FieldError(message, fields);
}

type FieldProps = {
  name: keyof Draft;
  label: string;
  required: boolean;
  error?: string;
  children: ReactNode;
};

function Field({ name, label, required, error, children }: FieldProps) {
  return (
    <div className={error ? 'field has-error' : 'field'}>
      <label htmlFor={`draft-${name}`}>
        {label}
        {required && (
          <span className="req" aria-hidden="true">
            {' *'}
          </span>
        )}
        {required && <span className="sr-only"> (required)</span>}
      </label>
      {children}
      {error && (
        <span className="field-error" id={`draft-${name}-error`} role="alert" aria-live="polite">
          {error}
        </span>
      )}
    </div>
  );
}

/** Loads the stored draft (when editing) and mounts the form once, so its state starts from it. */
export function IssueDraftPage({ me }: { me: PortalUser }) {
  const params = useParams();
  const editing = params.id !== undefined;
  const id = editing ? Number(params.id) : 0;
  const issue = useIssue(id);
  if (!hasRole(me, 'ISSUE_OFFICER')) return <p className="alert error">Issue Officer role required.</p>;
  if (editing && issue.isPending) return <LoadingState label="Loading draft…" />;
  if (editing && (issue.isError || issue.data?.status !== 'DRAFT' || issue.data.created_by !== me.id)) {
    return <p className="alert error">Draft unavailable.</p>;
  }
  return <DraftForm key={id} existing={editing ? issue.data : undefined} />;
}

function DraftForm({ existing }: { existing?: Issue }) {
  const navigate = useNavigate();
  const qc = useQueryClient();
  const products = useProducts();
  const related = useIssues({ status: 'SUBMITTED' });
  const recurring = useIssues({ status: 'CLOSED' });
  const [draft, setDraft] = useState<Draft>(() => (existing ? draftFromIssue(existing) : blankDraft()));
  const productAnnouncements = useActiveAnnouncements(draft.product || null);
  const [stored, setStored] = useState<Stored | null>(existing ? { id: existing.id, version: existing.version ?? 1 } : null);
  const [errors, setErrors] = useState<DraftErrors>({});
  const [attachments, setAttachments] = useState<QueuedFile[]>([]);
  const [suggestionInput, setSuggestionInput] = useState({ title: '', description: '', product: null as number | null, module: null as number | null });
  const [selectedLabel, setSelectedLabel] = useState<{ id: number; name: string } | null>(null);
  const [labelTouched, setLabelTouched] = useState(false);
  const [submissionComment, setSubmissionComment] = useState('');
  const [maskReviewOpen, setMaskReviewOpen] = useState(false);
  const [previewIssueId, setPreviewIssueId] = useState<number | null>(null);

  useEffect(() => {
    const timer = window.setTimeout(() => setSuggestionInput({ title: draft.title ?? '', description: draft.description ?? '', product: draft.product ?? null, module: draft.module ?? null }), 500);
    return () => window.clearTimeout(timer);
  }, [draft.title, draft.description, draft.product, draft.module]);

  const suggestions = useQuery({
    queryKey: ['search-suggestions', suggestionInput.title, suggestionInput.description],
    enabled: suggestionInput.title.trim().length > 2 || suggestionInput.description.trim().length > 8,
    retry: false,
    queryFn: async () => {
      const { data, error } = await api.POST('/api/search/suggestions/', { body: suggestionInput });
      if (!data) throw new Error(errorMessage(error));
      return data;
    },
  });
  const feedback = useMutation({
    mutationFn: async (candidateIssue: number) => {
      const { data, error } = await api.POST('/api/search/feedback/', {
        body: { kind: 'duplicate', accepted: false, candidate_issue: candidateIssue },
      });
      if (!data) throw new Error(errorMessage(error));
    },
  });
  const labelFeedback = useMutation({
    mutationFn: async ({ issue, label, accepted }: { issue: number; label: number | null; accepted: boolean }) => {
      const { data, error } = await api.POST('/api/search/feedback/', {
        body: { kind: 'label', accepted, issue, label },
      });
      if (!data) throw new Error(errorMessage(error));
    },
  });
  const maskPreview = useMutation({
    mutationFn: async () => {
      const fields = {
        title: draft.title ?? '',
        description: draft.description ?? '',
        acceptance_criteria: draft.acceptance_criteria ?? '',
        environment: draft.environment ?? '',
        steps_to_reproduce: draft.steps_to_reproduce ?? '',
        expected_result: draft.expected_result ?? '',
        actual_result: draft.actual_result ?? '',
      };
      const { data, error } = await api.POST('/api/issues/masking-preview/', { body: { fields } });
      if (!data) throw new Error(errorMessage(error));
      return data;
    },
  });

  const addAttachments = (files: File[], original?: File) => {
    setAttachments(current => [
      ...current,
      ...files.map((file, index) => {
        const validationError = validateAttachment(file) ?? undefined;
        return {
          key: `${file.name}-${file.size}-${file.lastModified}-${Date.now()}-${index}`,
          file,
          original,
          status: validationError ? ('error' as const) : ('ready' as const),
          validationError,
          error: validationError,
        };
      }),
    ]);
  };

  const imageCheck = useImageCheck(addAttachments);

  const updateAttachment = (key: string, change: Partial<QueuedFile>) => {
    setAttachments(current => current.map(item => (item.key === key ? { ...item, ...change } : item)));
  };

  const set = <K extends keyof Draft>(key: K, value: Draft[K]) => {
    setDraft(current => ({ ...current, [key]: value }));
    setErrors(current => {
      if (!(key in current)) return current;
      const next = { ...current };
      delete next[key];
      return next;
    });
  };

  const onDescriptionPaste = usePasteImages(
    () => draft.description ?? '',
    value => set('description', value),
    imageCheck.intercept,
  );

  const persist = async (): Promise<Stored> => {
    if (stored) {
      const { data, error, response } = await api.PATCH('/api/issues/{id}/', {
        params: { path: { id: stored.id } },
        body: { ...draft, version: stored.version },
      });
      if (response.status === 409) throw new Error('This request was changed by someone else — reload.');
      if (!data) throw serverError(error);
      return { id: data.id, version: data.version ?? 1 };
    }
    const { data, error } = await api.POST('/api/issues/', { body: draft });
    if (!data) throw serverError(error);
    return { id: data.id, version: data.version ?? 1 };
  };

  const save = useMutation({
    mutationFn: async (submit: boolean) => {
      const saved = await persist();
      setStored(saved);
      let uploadFailed = false;
      for (const item of attachments) {
        if (item.validationError || item.status === 'uploaded') {
          if (item.validationError) uploadFailed = true;
          continue;
        }
        updateAttachment(item.key, { status: 'uploading', error: undefined });
        try {
          await uploadAttachment(saved.id, item.file);
          updateAttachment(item.key, { status: 'uploaded' });
        } catch (error) {
          uploadFailed = true;
          updateAttachment(item.key, {
            status: 'error',
            error: error instanceof Error ? error.message : 'Upload failed.',
          });
        }
      }
      if (uploadFailed) {
        throw new Error('Your draft was saved, but one or more attachments could not be uploaded.');
      }
      if (labelTouched) {
        await labelFeedback.mutateAsync({ issue: saved.id, label: selectedLabel?.id ?? null, accepted: selectedLabel !== null });
      }
      if (!submit) return saved.id;
      const { data, error } = await api.POST('/api/issues/{id}/submit/', { params: { path: { id: saved.id } }, body: { comment: submissionComment } });
      if (!data) {
        const failure = serverError(error);
        failure.message = `Your draft was saved but not submitted. ${failure.message}`;
        throw failure;
      }
      return data.id;
    },
    onSuccess: id => {
      qc.invalidateQueries({ queryKey: ISSUE_KEY });
      qc.invalidateQueries({ queryKey: ['report'] });
      navigate(`/issues/${id}`);
    },
    onError: error => {
      if (error instanceof FieldError) setErrors(error.fields);
    },
  });

  const run = (event: FormEvent | null, mode: 'save' | 'submit') => {
    event?.preventDefault();
    const found = validateDraft(draft, mode);
    setErrors(found);
    if (hasErrors(found)) return;
    save.mutate(mode === 'submit');
  };

  const required = new Set<keyof Draft>(requiredFields(draft.request_type));
  const selected = (products.data ?? []).find((p: Product) => p.id === draft.product);
  const field = (name: keyof Draft, label: string) => ({
    name,
    label,
    required: required.has(name),
    error: errors[name],
  });
  const pasteProps = (name: string) => (name === 'description' ? { onPaste: onDescriptionPaste } : {});
  const text = (name: 'environment' | 'steps_to_reproduce' | 'expected_result' | 'actual_result' | 'description', rows: number) => (
    <>
      <textarea
        id={`draft-${name}`}
        {...fieldAccessibility(name, errors[name])}
        {...pasteProps(name)}
        rows={rows}
        value={draft[name] ?? ''}
        onChange={e => set(name, e.target.value)}
      />
      {name === 'description' && <span className="paste-hint">Tip: paste a screenshot with Ctrl+V.</span>}
    </>
  );

  return (
    <section className="stack">
      <PageHeader
        title={existing ? `Edit ${existing.reference}` : 'New request'}
        subtitle="Fields marked * are required before you can submit."
      />
        {draft.product && (productAnnouncements.data ?? []).filter(item => item.severity === 'KNOWN_ISSUE' || item.severity === 'OUTAGE').map(item => (
          <aside className={`alert ${item.severity === 'OUTAGE' ? 'error' : 'warning'}`} style={{ borderInlineStart: `4px solid ${item.severity === 'OUTAGE' ? '#dc2626' : '#d97706'}` }} key={item.id} role="status">
            <strong>Known issue: {item.title}</strong> — {item.body} — you may not need to raise a new request.
          </aside>
        ))}
      <form className="card form-grid" onSubmit={e => run(e, 'submit')} noValidate>
        <Field {...field('title', 'Title')}>
          <input
            id="draft-title"
            {...fieldAccessibility('title', errors.title)}
            maxLength={200}
            value={draft.title ?? ''}
            onChange={e => set('title', e.target.value)}
          />
        </Field>
        <Field {...field('description', 'Description')}>{text('description', 4)}</Field>
        <Field {...field('acceptance_criteria', 'Acceptance criteria')}>
          <textarea
            id="draft-acceptance_criteria"
            {...fieldAccessibility('acceptance_criteria', errors.acceptance_criteria)}
            rows={3}
            maxLength={20000}
            value={draft.acceptance_criteria ?? ''}
            onChange={event => set('acceptance_criteria', event.target.value)}
            placeholder="What should the Issue Verifier confirm?"
          />
        </Field>
        <div className="privacy-review-actions">
          <button type="button" className="btn small ghost" onClick={() => { setMaskReviewOpen(true); maskPreview.mutate(); }} disabled={maskPreview.isPending}>
            {maskPreview.isPending ? 'Checking privacy…' : 'Review privacy masking'}
          </button>
          <span className="muted small">Sensitive values are masked before saving or suggestion processing.</span>
        </div>
        {maskReviewOpen && maskPreview.data && (
          <aside className="alert info privacy-review" aria-label="Privacy masking review">
            <strong>Privacy review</strong>
            <p className="small">This is the copy that will be retained. Review it, then apply it to the draft if it looks correct.</p>
            {maskPreview.data.detected_types.length === 0 && <p className="small">No supported sensitive patterns were detected.</p>}
            {Object.entries(maskPreview.data.masked_fields).map(([key, value]) => (
              <p className="small" key={key}><strong>{key.replaceAll('_', ' ')}:</strong> {value || '—'}</p>
            ))}
            <div className="actions">
              <button type="button" className="btn small primary" onClick={() => {
                const next = { ...draft };
                for (const [key, value] of Object.entries(maskPreview.data.masked_fields)) {
                  if (key in next) (next as Record<string, unknown>)[key] = value;
                }
                setDraft(next);
                setMaskReviewOpen(false);
              }}>Use masked copy</button>
              <button type="button" className="btn small ghost" onClick={() => setMaskReviewOpen(false)}>Keep editing</button>
            </div>
          </aside>
        )}
        {maskReviewOpen && maskPreview.isError && <p className="alert error small">Privacy preview is unavailable; the server will still mask text before persistence.</p>}
        {suggestions.data?.available && (
          <aside className="suggestion-panel" aria-label="Possible duplicate requests" aria-live="polite">
            <div>
              <strong>Helpful matches</strong>
              <p className="muted small">These are private, tenant-scoped suggestions. Your request still saves normally if suggestions are unavailable.</p>
            </div>
            {(suggestions.data.duplicates ?? []).map((row, index) => {
              const candidateId = row?.id;
              if (row == null || typeof candidateId !== 'number' || typeof row.title !== 'string') return null;
              const status = typeof row.status === 'string' ? row.status : '';
              return (
                <div className="suggestion-row" key={candidateId}>
                  <span><button type="button" className="issue-preview-link" onClick={() => setPreviewIssueId(candidateId)}>{typeof row.reference === 'string' ? row.reference : `Match ${index + 1}`} · {row.title}</button><small className="muted">{statusLabel(status)}</small></span>
                  <button type="button" className="btn small ghost" onClick={() => feedback.mutate(candidateId)} disabled={feedback.isPending}>Not a match</button>
                </div>
              );
            })}
            {(suggestions.data.labels ?? []).length > 0 && (
              <div className="suggestion-labels">
                <span className="muted small">Suggested labels:</span>
                {(suggestions.data.labels ?? []).map(row => {
                  if (typeof row.id !== 'number' || typeof row.name !== 'string') return null;
                  const active = selectedLabel?.id === row.id;
                  return (
                    <button
                      type="button"
                      className={active ? 'chip ok' : 'chip'}
                      key={row.id}
                      onClick={() => { setSelectedLabel({ id: row.id as number, name: row.name as string }); setLabelTouched(true); }}
                    >
                      {row.name} {active ? '✓' : 'Use'}
                    </button>
                  );
                })}
                <button type="button" className="btn small ghost" onClick={() => { setSelectedLabel(null); setLabelTouched(true); }}>Remove</button>
              </div>
            )}
            {selectedLabel && <p className="muted small">Selected label: <strong>{selectedLabel.name}</strong></p>}
          </aside>
        )}
        {suggestions.isError && <p className="muted small" aria-live="polite">Suggestions are temporarily unavailable; you can continue.</p>}
        <div className="form-row">
          <Field {...field('request_type', 'Type')}>
            <select
              id="draft-request_type"
              {...fieldAccessibility('request_type', errors.request_type)}
              value={draft.request_type ?? ''}
              onChange={e => set('request_type', e.target.value as Draft['request_type'])}
            >
              {TYPE_CODES.map(x => (
                <option key={x} value={x}>
                  {typeLabel(x)}
                </option>
              ))}
            </select>
          </Field>
          <Field {...field('priority', 'Priority')}>
            <select
              id="draft-priority"
              {...fieldAccessibility('priority', errors.priority)}
              value={draft.priority ?? ''}
              onChange={e => set('priority', e.target.value as Draft['priority'])}
            >
              {PRIORITY_CODES.map(x => (
                <option key={x} value={x}>
                  {priorityLabel(x)}
                </option>
              ))}
            </select>
          </Field>
        </div>
        <div className="form-row">
          <Field {...field('product', 'Product')}>
            <select
              id="draft-product"
              {...fieldAccessibility('product', errors.product)}
              value={draft.product ?? ''}
              onChange={e => {
                set('product', e.target.value ? Number(e.target.value) : null);
                set('module', null);
              }}
            >
              <option value="">Select product</option>
              {(products.data ?? []).map((p: Product) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </select>
          </Field>
          <Field {...field('module', 'Module')}>
            <select
              id="draft-module"
              {...fieldAccessibility('module', errors.module)}
              value={draft.module ?? ''}
              onChange={e => set('module', e.target.value ? Number(e.target.value) : null)}
            >
              <option value="">No module</option>
              {selected?.modules
                .filter(m => m.is_active)
                .map(m => (
                  <option key={m.id} value={m.id}>
                    {m.name}
                  </option>
                ))}
            </select>
          </Field>
        </div>
        <Field {...field('related_request', 'Related request')}>
          <select
            id="draft-related_request"
            {...fieldAccessibility('related_request', errors.related_request)}
            value={draft.related_request ?? ''}
            onChange={e => set('related_request', e.target.value ? Number(e.target.value) : null)}
          >
            <option value="">None</option>
            {(related.data ?? [])
              .filter(r => r.id !== stored?.id)
              .map(r => (
                <option key={r.id} value={r.id}>
                  {r.reference} — {r.title}
                </option>
              ))}
          </select>
        </Field>
        <Field {...field('recurring_of', 'Recurring request of')}>
          <select
            id="draft-recurring_of"
            {...fieldAccessibility('recurring_of', errors.recurring_of)}
            value={draft.recurring_of ?? ''}
            onChange={event => set('recurring_of', event.target.value ? Number(event.target.value) : null)}
          >
            <option value="">Not a recurring request</option>
            {(recurring.data ?? []).filter(row => row.id !== stored?.id && (!existing || row.created_at < existing.created_at)).map(row => (
              <option key={row.id} value={row.id}>{row.reference} — {row.title}</option>
            ))}
          </select>
        </Field>
        {draft.request_type === 'BUG' && (
          <fieldset className="bug-evidence">
            <legend>Bug evidence</legend>
            <Field {...field('environment', 'Environment')}>{text('environment', 2)}</Field>
            <Field {...field('steps_to_reproduce', 'Steps to reproduce')}>{text('steps_to_reproduce', 3)}</Field>
            <Field {...field('expected_result', 'Expected result')}>{text('expected_result', 2)}</Field>
            <Field {...field('actual_result', 'Actual result')}>{text('actual_result', 2)}</Field>
          </fieldset>
        )}
        <fieldset className="attachment-section">
          <legend>Attachments</legend>
          <Dropzone
            accept={ATTACHMENT_ACCEPT}
            disabled={save.isPending}
            onFiles={imageCheck.intercept}
            helper="PNG, JPG, GIF, PDF, TXT, LOG, CSV, ZIP, DOCX, XLSX or PPTX. Maximum 10 MB per file."
          />
          {attachments.length > 0 && (
            <ul className="upload-queue" aria-label="Files selected for upload">
              {attachments.map(item => (
                <li key={item.key} className={item.status === 'error' ? 'has-error' : ''}>
                  <PendingIcon file={item.file} />
                  <span className="file-summary">
                    <strong>{item.file.name}</strong>
                    {item.original && <span className="checked-chip">Checked</span>}
                    <span className="muted">
                      {formatFileSize(item.file.size)} · {item.status}
                    </span>
                    {item.error && <span className="field-error">{item.error}</span>}
                    <DocumentCheckNotice file={item.file} />
                  </span>
                  <button
                    type="button"
                    className="btn small ghost"
                    disabled={save.isPending}
                    onClick={() => setAttachments(current => current.filter(file => file.key !== item.key))}
                  >
                    Remove
                  </button>
                  {item.original && (
                    <button
                      type="button"
                      className="btn small ghost"
                      disabled={save.isPending}
                      onClick={() => imageCheck.editAgain(item.original!, edited => updateAttachment(item.key, { file: edited }))}
                    >
                      Edit again
                    </button>
                  )}
                </li>
              ))}
            </ul>
          )}
        </fieldset>
        {imageCheck.dialog}
        {products.isError && <ErrorState error={products.error} />}
        {save.isError && <ErrorState error={save.error} />}
        {hasErrors(errors) && !save.isError && (
          <p className="alert error" role="alert" aria-live="polite">
            Please fix the highlighted fields.
          </p>
        )}
        <label>Submission comment (optional)<textarea rows={2} value={submissionComment} onChange={event => setSubmissionComment(event.target.value)} maxLength={5000} /></label>
        <div className="actions">
          <button type="button" className="btn" disabled={save.isPending} onClick={() => run(null, 'save')}>
            {save.isPending ? 'Saving…' : 'Save draft'}
          </button>
          <button type="submit" className="btn primary" disabled={save.isPending}>
            Submit request
          </button>
        </div>
      </form>
      {previewIssueId !== null && <IssuePreviewDialog id={previewIssueId} openInNewTab onClose={() => setPreviewIssueId(null)} />}
    </section>
  );
}
