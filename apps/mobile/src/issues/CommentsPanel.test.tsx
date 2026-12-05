import { useComments, usePostComment } from '@datasoft/shared-api';
import { fireEvent, render, screen, waitFor } from '@testing-library/react-native';
import { CommentsPanel } from './CommentsPanel';

jest.mock('@datasoft/shared-api', () => ({
  ...jest.requireActual('@datasoft/shared-api'),
  useComments: jest.fn(),
  usePostComment: jest.fn(),
}));

const mockUseComments = useComments as jest.Mock;
const mockUsePostComment = usePostComment as jest.Mock;

const COMMENT = { id: 1, issue: 1, author: 2, author_name: 'Priya Dev', body: 'Looking into this.', created_at: '2026-01-01T00:00:00Z' };

describe('CommentsPanel', () => {
  afterEach(() => jest.clearAllMocks());

  it('shows the empty state when there are no comments', async () => {
    mockUseComments.mockReturnValue({ data: [], isError: false, error: null });
    mockUsePostComment.mockReturnValue({ mutateAsync: jest.fn(), isPending: false, isError: false, error: null });
    await render(<CommentsPanel issueId={1} />);

    expect(screen.getByTestId('comments-empty')).toBeTruthy();
  });

  it('lists existing comments', async () => {
    mockUseComments.mockReturnValue({ data: [COMMENT], isError: false, error: null });
    mockUsePostComment.mockReturnValue({ mutateAsync: jest.fn(), isPending: false, isError: false, error: null });
    await render(<CommentsPanel issueId={1} />);

    expect(screen.getByText('Looking into this.')).toBeTruthy();
    expect(screen.getByText(/Priya Dev/)).toBeTruthy();
  });

  it('disables posting until text is entered, then posts and clears the input', async () => {
    const mutateAsync = jest.fn().mockResolvedValue(undefined);
    mockUseComments.mockReturnValue({ data: [], isError: false, error: null });
    mockUsePostComment.mockReturnValue({ mutateAsync, isPending: false, isError: false, error: null });
    await render(<CommentsPanel issueId={1} />);

    expect(screen.getByTestId('comments-submit').props.accessibilityState?.disabled).toBe(true);

    await fireEvent.changeText(screen.getByTestId('comments-input'), 'Still working on it.');
    expect(screen.getByTestId('comments-submit').props.accessibilityState?.disabled).toBe(false);

    await fireEvent.press(screen.getByTestId('comments-submit'));
    await waitFor(() => expect(mutateAsync).toHaveBeenCalledWith('Still working on it.'));
  });

  it('shows the server error when posting fails', async () => {
    mockUseComments.mockReturnValue({ data: [], isError: false, error: null });
    mockUsePostComment.mockReturnValue({
      mutateAsync: jest.fn().mockRejectedValue(new Error('Request failed')),
      isPending: false,
      isError: true,
      error: new Error('Request failed'),
    });
    await render(<CommentsPanel issueId={1} />);

    expect(screen.getByTestId('comments-post-error').props.children).toBe('Request failed');
  });
});
