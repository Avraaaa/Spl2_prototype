import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { errorMessage } from './authHooks';
import { getApiClient } from './client';

export function commentsKey(issueId: number) {
  return ['issues', issueId, 'comments'] as const;
}

export function useComments(issueId: number) {
  return useQuery({
    queryKey: commentsKey(issueId),
    queryFn: async () => {
      const { data, error } = await getApiClient().GET('/api/issues/{id}/comments/', { params: { path: { id: issueId } } });
      if (!data) throw new Error(errorMessage(error));
      return data;
    },
  });
}

export function usePostComment(issueId: number) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (body: string) => {
      const { data, error } = await getApiClient().POST('/api/issues/{id}/comments/', {
        params: { path: { id: issueId } },
        body: { body },
      });
      if (!data) throw new Error(errorMessage(error));
      return data;
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: commentsKey(issueId) }),
  });
}
