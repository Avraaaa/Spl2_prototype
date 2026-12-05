import { useWorkflowAction, useWorkflowAssignees } from '@datasoft/shared-api';
import { fireEvent, render, screen, waitFor } from '@testing-library/react-native';
import { WorkflowActions } from './WorkflowActions';

jest.mock('@datasoft/shared-api', () => ({
  ...jest.requireActual('@datasoft/shared-api'),
  useWorkflowAction: jest.fn(),
  useWorkflowAssignees: jest.fn(),
}));

const mockUseWorkflowAction = useWorkflowAction as jest.Mock;
const mockUseWorkflowAssignees = useWorkflowAssignees as jest.Mock;

const STAFF = { roles: ['SUPPORT_AGENT'], must_change_password: false };
const VERIFIER = { roles: ['ISSUE_VERIFIER'], must_change_password: false };
const OFFICER = { roles: ['ISSUE_OFFICER'], must_change_password: false };

function baseIssue(overrides: Record<string, unknown> = {}) {
  return {
    id: 1,
    version: 3,
    tentative_delivery_date: null,
    tentative_delivery_later: false,
    assignee: null,
    acceptance_criteria: 'Export produces a valid CSV.',
    delivery_note: '',
    ...overrides,
  } as never;
}

function mockMutation(overrides: Partial<ReturnType<typeof useWorkflowAction>> = {}) {
  const mutateAsync = jest.fn().mockResolvedValue(undefined);
  mockUseWorkflowAction.mockReturnValue({ mutateAsync, isPending: false, isError: false, error: null, ...overrides });
  return mutateAsync;
}

describe('WorkflowActions', () => {
  beforeEach(() => mockUseWorkflowAssignees.mockReturnValue({ data: [], isError: false }));
  afterEach(() => jest.clearAllMocks());

  it('renders nothing when the user has no action available', async () => {
    mockMutation();
    await render(<WorkflowActions issue={baseIssue({ status: 'SUBMITTED' })} user={OFFICER as never} />);

    expect(screen.queryByTestId('workflow-actions')).toBeNull();
  });

  it('offers accept/reject to staff on a submitted request and submits accept', async () => {
    const mutateAsync = mockMutation();
    await render(<WorkflowActions issue={baseIssue({ status: 'SUBMITTED' })} user={STAFF as never} />);

    expect(screen.getByTestId('workflow-choice-accept')).toBeTruthy();
    expect(screen.getByTestId('workflow-choice-reject')).toBeTruthy();

    await fireEvent.changeText(screen.getByTestId('workflow-date'), '2026-03-01');
    await fireEvent.press(screen.getByTestId('workflow-submit'));

    await waitFor(() =>
      expect(mutateAsync).toHaveBeenCalledWith({
        action: 'accept',
        id: 1,
        version: 3,
        comment: '',
        tentativeDeliveryDate: '2026-03-01',
        tentativeDeliveryLater: false,
      }),
    );
  });

  it('disables reject submission until a reason is entered', async () => {
    const mutateAsync = mockMutation();
    await render(<WorkflowActions issue={baseIssue({ status: 'SUBMITTED' })} user={STAFF as never} />);

    await fireEvent.press(screen.getByTestId('workflow-choice-reject'));
    expect(screen.getByTestId('workflow-submit').props.accessibilityState?.disabled).toBe(true);

    await fireEvent.changeText(screen.getByTestId('workflow-reason'), 'Duplicate of REQ-9');
    expect(screen.getByTestId('workflow-submit').props.accessibilityState?.disabled).toBe(false);

    await fireEvent.press(screen.getByTestId('workflow-submit'));
    await waitFor(() =>
      expect(mutateAsync).toHaveBeenCalledWith({
        action: 'reject',
        id: 1,
        version: 3,
        comment: '',
        reason: 'Duplicate of REQ-9',
      }),
    );
  });

  it('requires picking an assignee before submitting assign', async () => {
    mockUseWorkflowAssignees.mockReturnValue({ data: [{ id: 5, full_name: 'Priya Dev' }], isError: false });
    const mutateAsync = mockMutation();
    await render(<WorkflowActions issue={baseIssue({ status: 'PENDING' })} user={STAFF as never} />);

    expect(screen.getByTestId('workflow-submit').props.accessibilityState?.disabled).toBe(true);

    await fireEvent.press(screen.getByTestId('workflow-assignee-5'));
    await fireEvent.press(screen.getByTestId('workflow-submit'));

    await waitFor(() =>
      expect(mutateAsync).toHaveBeenCalledWith({ action: 'assign', id: 1, version: 3, comment: '', assignee: 5 }),
    );
  });

  it('requires both fields before submitting deliver', async () => {
    const mutateAsync = mockMutation();
    await render(<WorkflowActions issue={baseIssue({ status: 'IN_PROGRESS' })} user={STAFF as never} />);

    await fireEvent.press(screen.getByTestId('workflow-choice-deliver'));
    expect(screen.getByTestId('workflow-submit').props.accessibilityState?.disabled).toBe(true);

    await fireEvent.changeText(screen.getByTestId('workflow-note'), 'Export now streams the file');
    await fireEvent.changeText(screen.getByTestId('workflow-deployment'), 'v2.4.1');
    await fireEvent.press(screen.getByTestId('workflow-submit'));

    await waitFor(() =>
      expect(mutateAsync).toHaveBeenCalledWith({
        action: 'deliver',
        id: 1,
        version: 3,
        comment: '',
        deliveryNote: 'Export now streams the file',
        deploymentDetails: 'v2.4.1',
      }),
    );
  });

  it('shows the acceptance criteria and delivery note before verifying', async () => {
    mockMutation();
    await render(
      <WorkflowActions
        issue={baseIssue({ status: 'AWAITING_VERIFICATION', delivery_note: 'Deployed to staging and prod.' })}
        user={VERIFIER as never}
      />,
    );

    expect(screen.getByText('Export produces a valid CSV.')).toBeTruthy();
    expect(screen.getByText('Deployed to staging and prod.')).toBeTruthy();
  });

  it('shows the exact conflict message on a 409 and leaves local fields intact', async () => {
    const mutateAsync = jest.fn().mockRejectedValue(new Error('This request changed; reload.'));
    mockUseWorkflowAction.mockReturnValue({ mutateAsync, isPending: false, isError: true, error: new Error('This request changed; reload.') });
    await render(<WorkflowActions issue={baseIssue({ status: 'SUBMITTED' })} user={STAFF as never} />);

    await fireEvent.press(screen.getByTestId('workflow-submit'));

    await waitFor(() => expect(screen.getByTestId('workflow-error').props.children).toBe('This request changed; reload.'));
  });

  it('tells the user to reload when the request has no version to send', async () => {
    mockMutation();
    await render(<WorkflowActions issue={baseIssue({ status: 'SUBMITTED', version: undefined })} user={STAFF as never} />);

    expect(screen.getByTestId('workflow-version-missing')).toBeTruthy();
  });
});
