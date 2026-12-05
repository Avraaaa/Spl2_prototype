import { useQuery } from '@tanstack/react-query';
import { errorMessage } from './authHooks';
import { getApiClient } from './client';

export function attachmentsKey(issueId: number) {
  return ['issues', issueId, 'attachments'] as const;
}

export function useAttachments(issueId: number) {
  return useQuery({
    queryKey: attachmentsKey(issueId),
    queryFn: async () => {
      const { data, error } = await getApiClient().GET('/api/issues/{id}/attachments/', { params: { path: { id: issueId } } });
      if (!data) throw new Error(errorMessage(error));
      return data;
    },
  });
}
