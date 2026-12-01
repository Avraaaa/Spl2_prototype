import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { api } from '../../api/client';
import { errorMessage } from '../auth/hooks';

export function useActiveAnnouncements(product?: number | null) {
  return useQuery({
    queryKey: ['active-announcements', product ?? null],
    enabled: product === undefined || product !== null,
    queryFn: async () => {
      const { data, error } = await api.GET('/api/announcements/active/', {
        params: product ? { query: { product } } : undefined,
      });
      if (!data) throw new Error(errorMessage(error));
      return data;
    },
    refetchInterval: 60_000,
  });
}

function dismissed(id: number): boolean {
  try {
    return window.localStorage.getItem(`announcement-dismissed-${id}`) === 'true';
  } catch {
    return false;
  }
}

function dismiss(id: number) {
  try {
    window.localStorage.setItem(`announcement-dismissed-${id}`, 'true');
  } catch {
    // Dismissal still applies for this render when storage is unavailable.
  }
}

const severityClass: Record<string, string> = {
  INFO: 'info', MAINTENANCE: 'warning', KNOWN_ISSUE: 'warning', OUTAGE: 'error', RESOLVED: 'success',
};

export function AnnouncementStrip() {
  const announcements = useActiveAnnouncements();
  const [hidden, setHidden] = useState<number[]>([]);
  const visible = (announcements.data ?? []).filter(item => !dismissed(item.id) && !hidden.includes(item.id));
  if (!visible.length) return null;
  return (
    <div className="announcement-strip" aria-label="Product announcements">
      {visible.map(item => (
          <aside key={item.id} className={`alert ${severityClass[item.severity] ?? 'info'}`} role="status" style={{ borderInlineStart: `4px solid ${{ INFO: '#2563eb', MAINTENANCE: '#d97706', KNOWN_ISSUE: '#d97706', OUTAGE: '#dc2626', RESOLVED: '#16a34a' }[item.severity] ?? '#2563eb'}` }}>
          <strong>{item.title}</strong> {item.body}
          <button type="button" className="icon-button" aria-label={`Dismiss ${item.title}`} onClick={() => { dismiss(item.id); setHidden(items => [...items, item.id]); }}>×</button>
        </aside>
      ))}
    </div>
  );
}
