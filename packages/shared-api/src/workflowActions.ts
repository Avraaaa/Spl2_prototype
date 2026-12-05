import { hasRole, type PortalUser } from './roles';

export type Action =
  | 'accept'
  | 'reject'
  | 'revise-date'
  | 'assign'
  | 'start'
  | 'deliver'
  | 'verify'
  | 'fail-verification'
  | 'close'
  | 'reopen';

export const WORKFLOW_ACTION_LABELS: Record<Action, string> = {
  accept: 'Accept',
  reject: 'Reject',
  'revise-date': 'Revise tentative date',
  assign: 'Assign or reassign',
  start: 'Start work',
  deliver: 'Deliver',
  verify: 'Verify',
  'fail-verification': 'Fail verification',
  close: 'Close',
  reopen: 'Reopen',
};

/** Which workflow transitions the signed-in user may attempt from the request's current
 * status. Server-side permission checks are authoritative; this only drives what the UI offers. */
export function availableActions(issue: { status?: string }, me: PortalUser): Action[] {
  const staff = hasRole(me, 'SUPPORT_AGENT') || hasRole(me, 'DATASOFT_ADMIN');
  const verifier = hasRole(me, 'ISSUE_VERIFIER');
  switch (issue.status) {
    case 'SUBMITTED':
      return staff ? ['accept', 'reject'] : [];
    case 'ACCEPTED':
      return staff ? ['assign', 'revise-date'] : [];
    case 'PENDING':
      return staff ? ['start', 'assign', 'revise-date'] : [];
    case 'IN_PROGRESS':
      return staff ? ['deliver', 'assign', 'revise-date'] : [];
    case 'AWAITING_VERIFICATION':
      return verifier ? ['verify', 'fail-verification'] : [];
    case 'VERIFIED':
      return staff ? ['close'] : [];
    case 'CLOSED':
      return staff || verifier || hasRole(me, 'ISSUE_OFFICER') ? ['reopen'] : [];
    default:
      return [];
  }
}
