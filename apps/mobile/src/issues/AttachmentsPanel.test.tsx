import { useAttachments } from '@datasoft/shared-api';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react-native';
import { AttachmentsPanel } from './AttachmentsPanel';
import { downloadAndShareAttachment, pickDocument, pickImage, uploadAttachment } from './attachmentUpload';

jest.mock('@datasoft/shared-api', () => ({
  ...jest.requireActual('@datasoft/shared-api'),
  useAttachments: jest.fn(),
}));
jest.mock('./attachmentUpload', () => ({
  pickDocument: jest.fn(),
  pickImage: jest.fn(),
  uploadAttachment: jest.fn(),
  downloadAndShareAttachment: jest.fn(),
}));

const mockUseAttachments = useAttachments as jest.Mock;
const mockPickDocument = pickDocument as jest.Mock;
const mockPickImage = pickImage as jest.Mock;
const mockUploadAttachment = uploadAttachment as jest.Mock;
const mockDownloadAndShareAttachment = downloadAndShareAttachment as jest.Mock;

function renderPanel(issueId: number, user: unknown) {
  return render(
    <QueryClientProvider client={new QueryClient()}>
      <AttachmentsPanel issueId={issueId} user={user as never} />
    </QueryClientProvider>,
  );
}

const USER = { id: 9 } as never;

const CLEAN_FILE = {
  id: 1,
  original_name: 'report.pdf',
  content_type: 'application/pdf',
  size: 2048,
  quarantine_status: 'CLEAN',
  uploaded_by: 9,
  comment: null,
  purged_at: null,
  created_at: '2026-01-01T00:00:00Z',
};

describe('AttachmentsPanel', () => {
  afterEach(() => jest.clearAllMocks());

  it('shows the empty state when there are no attachments', async () => {
    mockUseAttachments.mockReturnValue({ data: [], isError: false, error: null });
    await renderPanel(1, USER);

    expect(screen.getByTestId('attachments-empty')).toBeTruthy();
  });

  it('lists attachments and lets the owner open one', async () => {
    mockUseAttachments.mockReturnValue({ data: [CLEAN_FILE], isError: false, error: null });
    mockDownloadAndShareAttachment.mockResolvedValue(undefined);
    await renderPanel(1, USER);

    expect(screen.getByText('report.pdf')).toBeTruthy();
    expect(screen.getByText(/You/)).toBeTruthy();

    await fireEvent.press(screen.getByTestId('attachment-download-1'));
    await waitFor(() => expect(mockDownloadAndShareAttachment).toHaveBeenCalledWith(1, 'report.pdf'));
  });

  it('hides the open button for a purged attachment', async () => {
    mockUseAttachments.mockReturnValue({
      data: [{ ...CLEAN_FILE, purged_at: '2026-02-01T00:00:00Z' }],
      isError: false,
      error: null,
    });
    await renderPanel(1, USER);

    expect(screen.queryByTestId('attachment-download-1')).toBeNull();
    expect(screen.getByText('Deleted after retention period')).toBeTruthy();
  });

  it('uploads a picked document and shows a success notice', async () => {
    mockUseAttachments.mockReturnValue({ data: [], isError: false, error: null });
    mockPickDocument.mockResolvedValue([{ uri: 'file:///a.pdf', name: 'a.pdf', mimeType: 'application/pdf', size: 100 }]);
    mockUploadAttachment.mockResolvedValue(undefined);
    await renderPanel(1, USER);

    await fireEvent.press(screen.getByTestId('attachments-add-file'));

    await waitFor(() => expect(mockUploadAttachment).toHaveBeenCalledWith(1, { uri: 'file:///a.pdf', name: 'a.pdf', mimeType: 'application/pdf', size: 100 }));
    await waitFor(() => expect(screen.getByTestId('attachments-notice').props.children).toBe('1 file uploaded.'));
  });

  it('rejects an oversized file before uploading it', async () => {
    mockUseAttachments.mockReturnValue({ data: [], isError: false, error: null });
    mockPickImage.mockResolvedValue([{ uri: 'file:///big.jpg', name: 'big.jpg', mimeType: 'image/jpeg', size: 11 * 1024 * 1024 }]);
    await renderPanel(1, USER);

    await fireEvent.press(screen.getByTestId('attachments-add-photo'));

    await waitFor(() => expect(screen.getByTestId('attachments-upload-error')).toBeTruthy());
    expect(mockUploadAttachment).not.toHaveBeenCalled();
  });
});
