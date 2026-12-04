import { useState, type FormEvent } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../../api/client';
import { errorMessage } from '../auth/hooks';
import { isStaff } from '../auth/nav';
import type { PortalUser } from '../auth/roles';
import type { components } from '../../api/generated/schema';
import { Dropzone } from '../ui/Dropzone';
import { EmptyState, ErrorState } from '../ui/EmptyState';
import { formatDateTime } from '../ui/format';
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

type ReplyTemplate = components['schemas']['ReplyTemplate'];

type QueuedFile = {
  key: string;
  file: File;
  status: 'ready' | 'uploading' | 'uploaded' | 'error';
  validationError?: string;
  error?: string;
  original?: File;
};

function PendingIcon({ file }: { file: File }) {
  const isImage = attachmentKind(file.name) === 'image';
  const url = useObjectUrl(isImage ? file : null);
  if (isImage && url) return <ThumbnailButton src={url} name={file.name} />;
  return <span className={`file-icon kind-${attachmentKind(file.name)}`} aria-hidden="true" />;
}

function queuedFiles(files: File[], original?: File): QueuedFile[] {
  return files.map((file, index) => {
    const validationError = validateAttachment(file) ?? undefined;
    return {
      key: `${file.name}-${file.size}-${file.lastModified}-${Date.now()}-${index}`,
      file,
      original,
      status: validationError ? 'error' : 'ready',
      validationError,
      error: validationError,
    };
  });
}

function UploadQueue({
  files,
  busy,
  remove,
  editAgain,
}: {
  files: QueuedFile[];
  busy: boolean;
  remove: (key: string) => void;
  editAgain?: (item: QueuedFile) => void;
}) {
  if (files.length === 0) return null;
  return (
    <ul className="upload-queue" aria-label="Files selected for upload">
      {files.map(item => (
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
          <button type="button" className="btn small ghost" disabled={busy} onClick={() => remove(item.key)}>
            Remove
          </button>
          {item.original && editAgain && (
            <button type="button" className="btn small ghost" disabled={busy} onClick={() => editAgain(item)}>
              Edit again
            </button>
          )}
        </li>
      ))}
    </ul>
  );
}

/** Comments visible to both sides (client and DataSoft). */
export function useComments(id: number, me: PortalUser) {
  return useQuery({
    queryKey: ['comments', me.id, id],
    queryFn: async () => {
      const { data, error } = await api.GET('/api/issues/{id}/comments/', { params: { path: { id } } });
      if (!data) throw new Error(errorMessage(error));
      return data;
    },
  });
}

export function CommentsPanel({ id, me }: { id: number; me: PortalUser }) {
  const qc = useQueryClient();
  const [body, setBody] = useState('');
  const [files, setFiles] = useState<QueuedFile[]>([]);
  const [postedCommentId, setPostedCommentId] = useState<number | null>(null);
  const [notice, setNotice] = useState('');
  const [templateError, setTemplateError] = useState('');
  const comments = useComments(id, me);
  const imageCheck = useImageCheck((added, original) => setFiles(current => [...current, ...queuedFiles(added, original)]));
  const onPaste = usePasteImages(() => body, setBody, imageCheck.intercept);
  const staff = isStaff(me);
  const [templateSearch, setTemplateSearch] = useState('');
  const templates = useQuery({
    queryKey: ['reply-templates', me.id],
    enabled: staff,
    queryFn: async () => {
      const { data, error } = await api.GET('/api/macros/templates/');
      if (!data) throw new Error(errorMessage(error));
      return data;
    },
  });
  const insertTemplate = async (template: ReplyTemplate) => {
    const { data, error } = await api.POST('/api/macros/templates/{id}/render/', {
      params: { path: { id: template.id } },
      body: { issue: id },
    });
    if (!data) throw new Error(errorMessage(error));
    setBody(current => current ? `${current}\n${data.body}` : data.body);
  };
  const updateFile = (key: string, change: Partial<QueuedFile>) => {
    setFiles(current => current.map(item => (item.key === key ? { ...item, ...change } : item)));
  };
  const add = useMutation({
    mutationFn: async () => {
      setNotice('');
      if (files.some(file => file.validationError)) throw new Error('Remove invalid attachments before posting.');
      let commentId = postedCommentId;
      if (!commentId) {
        const { data, error } = await api.POST('/api/issues/{id}/comments/', {
          params: { path: { id } },
          body: { body },
        });
        if (!data) throw new Error(errorMessage(error));
        commentId = data.id;
        setPostedCommentId(commentId);
        setBody('');
        qc.invalidateQueries({ queryKey: ['comments', me.id, id] });
      }
      let failed = false;
      for (const item of files) {
        if (item.status === 'uploaded') continue;
        updateFile(item.key, { status: 'uploading', error: undefined });
        try {
          await uploadAttachment(id, item.file, commentId);
          updateFile(item.key, { status: 'uploaded' });
        } catch (error) {
          failed = true;
          updateFile(item.key, {
            status: 'error',
            error: error instanceof Error ? error.message : 'Upload failed.',
          });
        }
      }
      if (failed) throw new Error('Comment posted, but one or more attachments failed. Retry to upload them.');
    },
    onSuccess: () => {
      setNotice(files.length ? 'Comment and attachments posted.' : 'Comment posted.');
      setBody('');
      setFiles([]);
      setPostedCommentId(null);
      qc.invalidateQueries({ queryKey: ['comments', me.id, id] });
      qc.invalidateQueries({ queryKey: ['attachments', me.id, id] });
    },
  });
  return (
    <div className="stack">
      {comments.isError && <ErrorState error={comments.error} />}
      {notice && <p className="alert success">{notice}</p>}
      {comments.data?.length === 0 && <EmptyState>No comments yet.</EmptyState>}
      {(comments.data ?? []).map(comment => (
        <div key={comment.id} className="comment">
          <strong>{comment.author_name}</strong> <span className="muted">· {formatDateTime(comment.created_at)}</span>
          <p>{comment.body}</p>
        </div>
      ))}
      <form
        className="stack"
        onSubmit={(event: FormEvent) => {
          event.preventDefault();
          add.mutate();
        }}
      >
        <label>
          Add a comment
          <textarea
            required={!postedCommentId}
            disabled={Boolean(postedCommentId)}
            rows={3}
            value={body}
            onChange={event => setBody(event.target.value)}
            onPaste={onPaste}
          />
          <span className="paste-hint">Tip: paste a screenshot with Ctrl+V.</span>
        </label>
        {staff && <fieldset className="stack">
          <legend>Insert template</legend>
          <label>Search templates<input type="search" value={templateSearch} onChange={event => setTemplateSearch(event.target.value)} placeholder="Search by name or category" /></label>
          {templates.isError && <ErrorState error={templates.error} />}
          {templateError && <p className="alert error" role="alert">{templateError}</p>}
          <div className="actions" role="list" aria-label="Matching reply templates">
            {(templates.data ?? []).filter(template => `${template.name} ${template.category}`.toLocaleLowerCase().includes(templateSearch.toLocaleLowerCase())).map(template => (
              <button key={template.id} type="button" className="btn small" disabled={add.isPending || Boolean(postedCommentId)} onClick={() => { setTemplateError(''); void insertTemplate(template).catch(reason => setTemplateError(reason instanceof Error ? reason.message : 'Could not render template.')); }}>
                {template.name}
              </button>
            ))}
          </div>
        </fieldset>}
        <Dropzone
          accept={ATTACHMENT_ACCEPT}
          disabled={add.isPending}
          onFiles={imageCheck.intercept}
          helper="Optional: attach PNG, JPG, GIF, PDF, TXT, LOG, CSV, ZIP, DOCX, XLSX or PPTX files up to 10 MB."
          label="Attach files to this comment"
        />
        <UploadQueue
          files={files}
          busy={add.isPending}
          remove={key => setFiles(current => current.filter(file => file.key !== key))}
          editAgain={item =>
            item.original &&
            imageCheck.editAgain(item.original, edited =>
              setFiles(current => current.map(file => (file.key === item.key ? { ...file, file: edited } : file))),
            )
          }
        />
        {add.isError && <ErrorState error={add.error} />}
        <div>
          <button className="btn primary" disabled={add.isPending || (!body.trim() && !postedCommentId)}>
            {add.isPending ? 'Posting…' : postedCommentId ? 'Retry attachments' : 'Post comment'}
          </button>
        </div>
      </form>
      {imageCheck.dialog}
    </div>
  );
}

export function AttachmentsPanel({ id, me }: { id: number; me: PortalUser }) {
  const qc = useQueryClient();
  const [selected, setSelected] = useState<QueuedFile[]>([]);
  const selectedCheck = useImageCheck((added, original) => setSelected(current => [...current, ...queuedFiles(added, original)]));
  const [commentId, setCommentId] = useState('');
  const [notice, setNotice] = useState('');
  const comments = useComments(id, me);
  const files = useQuery({
    queryKey: ['attachments', me.id, id],
    queryFn: async () => {
      const { data, error } = await api.GET('/api/issues/{id}/attachments/', { params: { path: { id } } });
      if (!data) throw new Error(errorMessage(error));
      return data;
    },
  });
  const updateFile = (key: string, change: Partial<QueuedFile>) => {
    setSelected(current => current.map(item => (item.key === key ? { ...item, ...change } : item)));
  };
  const upload = useMutation({
    mutationFn: async () => {
      setNotice('');
      if (selected.length === 0) throw new Error('Choose at least one file.');
      if (selected.some(file => file.validationError)) throw new Error('Remove invalid files before uploading.');
      let failed = false;
      for (const item of selected) {
        if (item.status === 'uploaded') continue;
        updateFile(item.key, { status: 'uploading', error: undefined });
        try {
          await uploadAttachment(id, item.file, commentId ? Number(commentId) : undefined);
          updateFile(item.key, { status: 'uploaded' });
        } catch (error) {
          failed = true;
          updateFile(item.key, {
            status: 'error',
            error: error instanceof Error ? error.message : 'Upload failed.',
          });
        }
      }
      if (failed) throw new Error('Some files could not be uploaded. Successful files are already saved.');
    },
    onSuccess: () => {
      setNotice(`${selected.length} file${selected.length === 1 ? '' : 's'} uploaded.`);
      setSelected([]);
      setCommentId('');
      qc.invalidateQueries({ queryKey: ['attachments', me.id, id] });
    },
  });
  const comment = (commentRef: number | null | undefined) => {
    const index = (comments.data ?? []).findIndex(item => item.id === commentRef);
    return index >= 0 ? `comment ${index + 1}` : 'a comment';
  };
  return (
    <div className="stack">
      {files.isError && <ErrorState error={files.error} />}
      {notice && <p className="alert success">{notice}</p>}
      {files.data?.length === 0 && <EmptyState>No attachments yet.</EmptyState>}
      <div className="attachment-list">
        {(files.data ?? []).map(item => {
          const download = `/api/attachments/${item.id}/download/`;
          const purged = Boolean(item.purged_at);
          const image = !purged && item.content_type.startsWith('image/');
          return (
            <article key={item.id} className="attachment-item">
              {image ? (
                <ThumbnailButton src={download} name={item.original_name} />
              ) : (
                <span className={`file-icon large kind-${attachmentKind(item.original_name)}`} aria-hidden="true" />
              )}
              <div className="file-summary">
                {purged ? (
                  <span>{item.original_name} <span className="chip warn">Deleted after retention period</span></span>
                ) : (
                  <a href={download}>{item.original_name}</a>
                )}
                <span className="muted">
                  {formatFileSize(item.size)} · Uploaded by{' '}
                  {item.uploaded_by === me.id ? me.full_name : isStaff(me) ? 'a client user' : 'DataSoft staff'}
                  {' · '}
                  {formatDateTime(item.created_at)}
                </span>
                <span className="attachment-tags">
                  {item.comment ? <span className="chip">Attached to {comment(item.comment)}</span> : null}
                  <span className={`chip ${item.quarantine_status === 'CLEAN' ? '' : 'warn'}`}>
                    {item.quarantine_status === 'CLEAN' ? 'Scan clean' : `Attachment ${item.quarantine_status.toLowerCase()}`}
                  </span>
                </span>
              </div>
            </article>
          );
        })}
      </div>
      <form
        className="stack attachment-upload"
        onSubmit={(event: FormEvent) => {
          event.preventDefault();
          upload.mutate();
        }}
      >
        <Dropzone
          accept={ATTACHMENT_ACCEPT}
          disabled={upload.isPending}
          onFiles={selectedCheck.intercept}
          helper="PNG, JPG, GIF, PDF, TXT, LOG, CSV, ZIP, DOCX, XLSX or PPTX. Maximum 10 MB per file."
        />
        <UploadQueue
          files={selected}
          busy={upload.isPending}
          remove={key => setSelected(current => current.filter(file => file.key !== key))}
          editAgain={item =>
            item.original &&
            selectedCheck.editAgain(item.original, edited =>
              setSelected(current => current.map(file => (file.key === item.key ? { ...file, file: edited } : file))),
            )
          }
        />
        <label>
          Attach to comment (optional)
          <select value={commentId} onChange={event => setCommentId(event.target.value)}>
            <option value="">The request itself</option>
            {(comments.data ?? []).map((item, index) => (
              <option key={item.id} value={item.id}>
                Comment {index + 1} by {item.author_name}
              </option>
            ))}
          </select>
        </label>
        {upload.isError && <ErrorState error={upload.error} />}
        <div>
          <button className="btn primary" disabled={upload.isPending || selected.length === 0}>
            {upload.isPending ? 'Uploading…' : `Upload ${selected.length || ''} file${selected.length === 1 ? '' : 's'}`}
          </button>
        </div>
      </form>
      {selectedCheck.dialog}
    </div>
  );
}
