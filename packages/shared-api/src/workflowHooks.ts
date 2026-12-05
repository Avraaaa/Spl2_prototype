import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { errorMessage } from './authHooks';
import { getApiClient } from './client';
import { ISSUE_KEY } from './issuesHooks';

/** A stale write: someone else changed this request first (optimistic version — see the
 * "Concurrent edits" note in phone_app.md). */
export class WorkflowConflictError extends Error {
  constructor() {
    super('This request changed; reload.');
    this.name = 'WorkflowConflictError';
  }
}

export function useWorkflowAssignees(enabled: boolean) {
  return useQuery({
    queryKey: ['workflow', 'assignees'],
    enabled,
    queryFn: async () => {
      const { data, error } = await getApiClient().GET('/api/issues/assignees/');
      if (!data) throw new Error(errorMessage(error));
      return data;
    },
  });
}

export type WorkflowActionInput =
  | {
      action: 'accept';
      id: number;
      version: number;
      comment?: string;
      tentativeDeliveryDate?: string | null;
      tentativeDeliveryLater?: boolean;
    }
  | { action: 'reject'; id: number; version: number; comment?: string; reason: string }
  | { action: 'assign'; id: number; version: number; comment?: string; assignee: number }
  | {
      action: 'deliver';
      id: number;
      version: number;
      comment?: string;
      deliveryNote: string;
      deploymentDetails: string;
    }
  | { action: 'verify'; id: number; version: number; comment?: string };

/** Accept, reject, assign, deliver and verify — the subset of workflow transitions the mobile
 * app offers today (see ADR note on later phases for start/revise-date/fail-verification/close/reopen). */
export function useWorkflowAction() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (input: WorkflowActionInput) => {
      const params = { path: { id: input.id } };
      const api = getApiClient();
      const result = await (() => {
        switch (input.action) {
          case 'accept':
            return api.POST('/api/issues/{id}/accept/', {
              params,
              body: {
                version: input.version,
                comment: input.comment,
                tentative_delivery_date: input.tentativeDeliveryLater ? null : (input.tentativeDeliveryDate ?? null),
                tentative_delivery_later: Boolean(input.tentativeDeliveryLater),
              },
            });
          case 'reject':
            return api.POST('/api/issues/{id}/reject/', {
              params,
              body: { version: input.version, comment: input.comment, reason: input.reason },
            });
          case 'assign':
            return api.POST('/api/issues/{id}/assign/', {
              params,
              body: { version: input.version, comment: input.comment, assignee: input.assignee },
            });
          case 'deliver':
            return api.POST('/api/issues/{id}/deliver/', {
              params,
              body: {
                version: input.version,
                comment: input.comment,
                delivery_note: input.deliveryNote,
                deployment_details: input.deploymentDetails,
              },
            });
          case 'verify':
            return api.POST('/api/issues/{id}/verify/', {
              params,
              body: { version: input.version, comment: input.comment },
            });
        }
      })();
      const { data, error, response } = result;
      if (response.status === 409) throw new WorkflowConflictError();
      if (!data) throw new Error(errorMessage(error));
      return data;
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ISSUE_KEY });
    },
  });
}
