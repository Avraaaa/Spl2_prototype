import { useCallback, useEffect, useRef, type ReactNode } from 'react';
import { Link } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { api } from '../../api/client';
import type { components } from '../../api/generated/schema';
import { errorMessage } from '../auth/hooks';
import { formatDateTime } from '../ui/format';
import { StatusBadge } from '../ui/StatusBadge';
import './IssuePreviewDialog.css';
import { previewErrorMessage, shouldClosePreviewOnKey } from './previewDialog.logic';
import { useProducts } from './hooks';

type Issue = components['schemas']['Issue'];

export function previewRequestHref(id: number) {
  return `/issues/${id}`;
}

export function previewLinkTarget(openInNewTab: boolean) {
  return openInNewTab ? { target: '_blank', rel: 'noopener' } : {};
}

function usePreviewIssue(id: number) {
  return useQuery({
    queryKey: ['issue-preview', id],
    enabled: Number.isInteger(id) && id > 0,
    retry: false,
    queryFn: async () => {
      const { data, error, response } = await api.GET('/api/issues/{id}/', { params: { path: { id } } });
      if (!data) {
        const privateMessage = previewErrorMessage(response.status);
        if (privateMessage) throw new Error(privateMessage);
        throw new Error(errorMessage(error, 'Request preview is unavailable.'));
      }
      return data;
    },
  });
}

export function IssuePreviewDialog({ id, openInNewTab = false, onClose, footerActions, actionError, onNavigate }: {
  id: number;
  openInNewTab?: boolean;
  onClose: () => void;
  footerActions?: ReactNode;
  actionError?: string;
  onNavigate?: () => void;
}) {
  const issue = usePreviewIssue(id);
  const opener = useRef<HTMLElement | null>(typeof document !== 'undefined' && document.activeElement instanceof HTMLElement ? document.activeElement : null);
  const heading = useRef<HTMLHeadingElement>(null);
  const dialog = useRef<HTMLDivElement>(null);

  const close = useCallback(() => {
    const restore = opener.current;
    onClose();
    window.requestAnimationFrame(() => restore?.focus());
  }, [onClose]);

  useEffect(() => { heading.current?.focus(); }, []);

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (shouldClosePreviewOnKey(event.key)) {
        event.preventDefault();
        close();
      }
      if (event.key !== 'Tab' || !dialog.current) return;
      const items = Array.from(dialog.current.querySelectorAll<HTMLElement>('a[href], button:not([disabled])'));
      if (items.length === 0) return;
      const first = items[0];
      const last = items[items.length - 1];
      if (!dialog.current.contains(document.activeElement)) {
        event.preventDefault();
        (event.shiftKey ? last : first)?.focus();
      } else if (event.shiftKey && (document.activeElement === first || document.activeElement === heading.current)) {
        event.preventDefault();
        last?.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first?.focus();
      }
    };
    document.addEventListener('keydown', onKeyDown);
    return () => document.removeEventListener('keydown', onKeyDown);
  }, [close]);

  return (
    <div className="issue-preview-backdrop" onClick={event => { if (event.target === event.currentTarget) close(); }}>
      <div className="issue-preview-dialog" role="dialog" aria-modal="true" aria-labelledby="issue-preview-heading" ref={dialog}>
        <header className="issue-preview-header">
          <div>
            <h2 id="issue-preview-heading" ref={heading} tabIndex={-1}>Request preview</h2>
            {issue.data && <p className="muted small">{issue.data.reference ?? `Request ${issue.data.id}`}</p>}
          </div>
          <button type="button" className="issue-preview-close" aria-label="Close" onClick={close}>×</button>
        </header>
        <div className="issue-preview-content" aria-live="polite">
          {issue.isPending && <p className="muted">Loading request preview…</p>}
          {issue.isError && <p className="alert error" role="alert">{issue.error.message}</p>}
          {issue.data && <PreviewDetails issue={issue.data} />}
        </div>
        <footer className="issue-preview-footer">
          {actionError && <p role="alert" className="alert error small">{actionError}</p>}
          <div className="actions">{footerActions}</div>
          <Link className="btn small" to={previewRequestHref(id)} {...previewLinkTarget(openInNewTab)} onClick={onNavigate}>Open full request</Link>
        </footer>
      </div>
    </div>
  );
}

function PreviewDetails({ issue }: { issue: Issue }) {
  const products = useProducts();
  const moduleName = (products.data ?? []).flatMap(product => product.modules ?? []).find(module => module.id === issue.module)?.name;
  return (
    <>
      <div className="issue-preview-title-row">
        <p className="issue-preview-reference">{issue.reference ?? `Request ${issue.id}`}</p>
        <StatusBadge status={issue.status ?? ''} />
      </div>
      <h3>{issue.title}</h3>
      <dl className="issue-preview-facts">
        <div><dt>Product</dt><dd>{issue.product_name ?? '—'}</dd></div>
        <div><dt>Module</dt><dd>{moduleName ?? '—'}</dd></div>
        <div><dt>Bank</dt><dd>{issue.organization_name}</dd></div>
        <div><dt>Created</dt><dd>{formatDateTime(issue.created_at)}</dd></div>
        <div><dt>Reported by</dt><dd>{issue.created_by_name}</dd></div>
      </dl>
      <section className="issue-preview-description">
        <h4>Description</h4>
        <p className="prewrap">{issue.description || 'No description provided.'}</p>
      </section>
    </>
  );
}
