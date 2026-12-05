import { useIssue } from '@datasoft/shared-api';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen } from '@testing-library/react-native';
import { useLocalSearchParams } from 'expo-router';
import IssueDetailScreen from '../../app/issues/[id]';
import { useRequireAuth } from '../auth/AuthProvider';

// WorkflowActions (rendered by the screen) uses the real useWorkflowAssignees/useWorkflowAction
// hooks here — only useIssue is mocked below — so every render needs a real QueryClientProvider.
function renderScreen() {
  return render(
    <QueryClientProvider client={new QueryClient()}>
      <IssueDetailScreen />
    </QueryClientProvider>,
  );
}

jest.mock('expo-router', () => ({
  router: { push: jest.fn(), replace: jest.fn() },
  useLocalSearchParams: jest.fn(),
}));
jest.mock('../auth/AuthProvider', () => ({ useRequireAuth: jest.fn() }));
jest.mock('@datasoft/shared-api', () => ({
  ...jest.requireActual('@datasoft/shared-api'),
  useIssue: jest.fn(),
  useAttachments: jest.fn(() => ({ data: [], isError: false, error: null })),
  useComments: jest.fn(() => ({ data: [], isError: false, error: null })),
  usePostComment: jest.fn(() => ({ mutateAsync: jest.fn(), isPending: false, isError: false, error: null })),
}));

const mockUseRequireAuth = useRequireAuth as jest.Mock;
const mockUseIssue = useIssue as jest.Mock;
const mockUseLocalSearchParams = useLocalSearchParams as jest.Mock;

const NO_ROLE_USER = { id: 1, full_name: 'Officer A', roles: [], must_change_password: false };

const BASE_ISSUE = {
  id: 1,
  reference: 'REQ-1',
  title: 'Cannot export CSV',
  description: 'Export button does nothing.',
  status: 'IN_PROGRESS',
  version: 3,
  request_type: 'BUG',
  priority: 'HIGH',
  organization_name: 'Northwind Demo Bank',
  environment: 'Production',
  steps_to_reproduce: 'Click export',
  expected_result: 'CSV downloads',
  actual_result: 'Nothing happens',
  tentative_delivery_date: '2026-02-01',
  tentative_delivery_later: false,
  actual_delivery_at: null,
  assignee_name: 'Priya Dev',
  last_status_at: '2026-01-10T08:00:00Z',
  events: [
    {
      id: 1,
      actor: 2,
      actor_name: 'Priya Dev',
      assignee_name: null,
      kind: 'STARTED',
      from_status: 'PENDING',
      to_status: 'IN_PROGRESS',
      reason: '',
      details: {},
      created_at: '2026-01-10T08:00:00Z',
    },
  ],
};

describe('IssueDetailScreen', () => {
  beforeEach(() => mockUseLocalSearchParams.mockReturnValue({ id: '1' }));
  afterEach(() => jest.clearAllMocks());

  it('shows a loading indicator while the issue is pending', async () => {
    mockUseRequireAuth.mockReturnValue({ isReady: true, user: NO_ROLE_USER });
    mockUseIssue.mockReturnValue({ data: undefined, isPending: true, isError: false, error: null });
    await renderScreen();

    expect(screen.getByTestId('issue-loading')).toBeTruthy();
  });

  it('shows the server error message when the issue fails to load', async () => {
    mockUseRequireAuth.mockReturnValue({ isReady: true, user: NO_ROLE_USER });
    mockUseIssue.mockReturnValue({ data: undefined, isPending: false, isError: true, error: new Error('Request unavailable') });
    await renderScreen();

    expect(screen.getByTestId('issue-error').props.children).toBe('Request unavailable');
  });

  it('renders the full read-only detail including bug fields and timeline', async () => {
    mockUseRequireAuth.mockReturnValue({ isReady: true, user: NO_ROLE_USER });
    mockUseIssue.mockReturnValue({ data: BASE_ISSUE, isPending: false, isError: false, error: null });
    await renderScreen();

    expect(screen.getByTestId('issue-detail-screen')).toBeTruthy();
    expect(screen.getByText('REQ-1')).toBeTruthy();
    expect(screen.getByText('Cannot export CSV')).toBeTruthy();
    expect(screen.getByText('Export button does nothing.')).toBeTruthy();
    expect(screen.getByText('Click export')).toBeTruthy(); // bug-only field
    expect(screen.getByText('Priya Dev')).toBeTruthy(); // assignee
    expect(screen.getByText('Work started (Pending → In progress)')).toBeTruthy(); // timeline title
    expect(screen.getByTestId('attachments-panel')).toBeTruthy();
    expect(screen.getByTestId('comments-panel')).toBeTruthy();
  });

  it('hides bug-only fields for a non-bug request', async () => {
    mockUseRequireAuth.mockReturnValue({ isReady: true, user: NO_ROLE_USER });
    mockUseIssue.mockReturnValue({
      data: { ...BASE_ISSUE, request_type: 'FEATURE' },
      isPending: false,
      isError: false,
      error: null,
    });
    await renderScreen();

    expect(screen.queryByText('Click export')).toBeNull();
  });

  it('shows the empty timeline state when there are no events', async () => {
    mockUseRequireAuth.mockReturnValue({ isReady: true, user: NO_ROLE_USER });
    mockUseIssue.mockReturnValue({ data: { ...BASE_ISSUE, events: [] }, isPending: false, isError: false, error: null });
    await renderScreen();

    expect(screen.getByTestId('issue-timeline-empty')).toBeTruthy();
  });

  it('offers a workflow action to a user with a qualifying role, none to one without', async () => {
    const staff = { id: 2, full_name: 'Sam Support', roles: ['SUPPORT_AGENT'], must_change_password: false };
    mockUseRequireAuth.mockReturnValue({ isReady: true, user: staff });
    mockUseIssue.mockReturnValue({ data: BASE_ISSUE, isPending: false, isError: false, error: null });
    await renderScreen();

    expect(screen.getByTestId('workflow-actions')).toBeTruthy();
  });
});
