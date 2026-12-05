import { useIssues } from '@datasoft/shared-api';
import { fireEvent, render, screen, waitFor } from '@testing-library/react-native';
import { router } from 'expo-router';
import IssueListScreen from '../../app/issues/index';
import { useRequireAuth } from '../auth/AuthProvider';

jest.mock('expo-router', () => ({ router: { push: jest.fn(), replace: jest.fn() } }));
jest.mock('../auth/AuthProvider', () => ({ useRequireAuth: jest.fn() }));
jest.mock('@datasoft/shared-api', () => ({
  ...jest.requireActual('@datasoft/shared-api'),
  useIssues: jest.fn(),
}));

const mockUseRequireAuth = useRequireAuth as jest.Mock;
const mockUseIssues = useIssues as jest.Mock;

const ISSUE_A = {
  id: 1,
  reference: 'REQ-1',
  title: 'Cannot export CSV',
  status: 'SUBMITTED',
  request_type: 'BUG',
  priority: 'HIGH',
  created_at: '2026-01-05T10:00:00Z',
};

describe('IssueListScreen', () => {
  afterEach(() => jest.clearAllMocks());

  it('shows a loading indicator while the session is not ready', async () => {
    mockUseRequireAuth.mockReturnValue({ isReady: false, user: undefined });
    mockUseIssues.mockReturnValue({ data: undefined, isPending: false, isError: false, error: null });
    await render(<IssueListScreen />);

    expect(screen.getByTestId('issues-loading')).toBeTruthy();
  });

  it('lists requests and shows an empty state when there are none', async () => {
    mockUseRequireAuth.mockReturnValue({ isReady: true, user: { full_name: 'Officer A' } });
    mockUseIssues.mockReturnValue({ data: [], isPending: false, isError: false, error: null });
    await render(<IssueListScreen />);

    expect(screen.getByTestId('issues-empty')).toBeTruthy();
  });

  it('renders a card per issue and navigates to its detail screen on press', async () => {
    mockUseRequireAuth.mockReturnValue({ isReady: true, user: { full_name: 'Officer A' } });
    mockUseIssues.mockReturnValue({ data: [ISSUE_A], isPending: false, isError: false, error: null });
    await render(<IssueListScreen />);

    expect(screen.getByText('REQ-1')).toBeTruthy();
    expect(screen.getByText('Cannot export CSV')).toBeTruthy();

    await fireEvent.press(screen.getByTestId('issue-card-1'));
    expect(router.push).toHaveBeenCalledWith('/issues/1');
  });

  it('shows the server error message when the query fails', async () => {
    mockUseRequireAuth.mockReturnValue({ isReady: true, user: { full_name: 'Officer A' } });
    mockUseIssues.mockReturnValue({ data: undefined, isPending: false, isError: true, error: new Error('Request unavailable') });
    await render(<IssueListScreen />);

    expect(screen.getByTestId('issues-error').props.children).toBe('Request unavailable');
  });

  it('re-queries with the selected status filter', async () => {
    mockUseRequireAuth.mockReturnValue({ isReady: true, user: { full_name: 'Officer A' } });
    mockUseIssues.mockReturnValue({ data: [], isPending: false, isError: false, error: null });
    await render(<IssueListScreen />);

    await fireEvent.press(screen.getByTestId('status-filter-SUBMITTED'));

    await waitFor(() =>
      expect(mockUseIssues).toHaveBeenLastCalledWith({ search: '', status: 'SUBMITTED' }, true),
    );
  });
});
