import * as DocumentPicker from 'expo-document-picker';
import { File } from 'expo-file-system';
import * as ImagePicker from 'expo-image-picker';
import * as Sharing from 'expo-sharing';
import { getActiveToken, getApiBaseUrl } from '../auth/apiToken';
import { downloadAndShareAttachment, pickDocument, pickImage, uploadAttachment } from './attachmentUpload';

jest.mock('expo-document-picker', () => ({ getDocumentAsync: jest.fn() }));
jest.mock('expo-image-picker', () => ({
  requestMediaLibraryPermissionsAsync: jest.fn(),
  launchImageLibraryAsync: jest.fn(),
}));
jest.mock('expo-sharing', () => ({ isAvailableAsync: jest.fn(), shareAsync: jest.fn() }));
jest.mock('expo-file-system', () => ({
  Paths: { cache: {} },
  File: Object.assign(jest.fn().mockImplementation(() => ({})), { downloadFileAsync: jest.fn() }),
}));
jest.mock('../auth/apiToken', () => ({ getActiveToken: jest.fn(), getApiBaseUrl: jest.fn() }));

const mockGetDocumentAsync = DocumentPicker.getDocumentAsync as jest.Mock;
const mockRequestMediaLibraryPermissionsAsync = ImagePicker.requestMediaLibraryPermissionsAsync as jest.Mock;
const mockLaunchImageLibraryAsync = ImagePicker.launchImageLibraryAsync as jest.Mock;
const mockIsAvailableAsync = Sharing.isAvailableAsync as jest.Mock;
const mockShareAsync = Sharing.shareAsync as jest.Mock;
const mockDownloadFileAsync = File.downloadFileAsync as jest.Mock;
const mockGetActiveToken = getActiveToken as jest.Mock;
const mockGetApiBaseUrl = getApiBaseUrl as jest.Mock;

describe('pickDocument', () => {
  afterEach(() => jest.clearAllMocks());

  it('returns an empty list when the picker is cancelled', async () => {
    mockGetDocumentAsync.mockResolvedValue({ canceled: true });
    expect(await pickDocument()).toEqual([]);
  });

  it('maps picked assets to PickedFile', async () => {
    mockGetDocumentAsync.mockResolvedValue({
      canceled: false,
      assets: [{ uri: 'file:///tmp/a.pdf', name: 'a.pdf', mimeType: 'application/pdf', size: 1024 }],
    });
    expect(await pickDocument()).toEqual([
      { uri: 'file:///tmp/a.pdf', name: 'a.pdf', mimeType: 'application/pdf', size: 1024 },
    ]);
  });
});

describe('pickImage', () => {
  afterEach(() => jest.clearAllMocks());

  it('throws when photo library permission is denied', async () => {
    mockRequestMediaLibraryPermissionsAsync.mockResolvedValue({ granted: false });
    await expect(pickImage()).rejects.toThrow('Photo library access was not granted.');
  });

  it('maps picked assets to PickedFile with a fallback name', async () => {
    mockRequestMediaLibraryPermissionsAsync.mockResolvedValue({ granted: true });
    mockLaunchImageLibraryAsync.mockResolvedValue({
      canceled: false,
      assets: [{ uri: 'file:///tmp/photo.jpg', fileName: null, mimeType: 'image/jpeg', fileSize: 2048 }],
    });
    const [picked] = await pickImage();
    expect(picked!.uri).toBe('file:///tmp/photo.jpg');
    expect(picked!.mimeType).toBe('image/jpeg');
    expect(picked!.size).toBe(2048);
    expect(picked!.name).toMatch(/^photo-\d+-0\.jpg$/);
  });
});

describe('uploadAttachment', () => {
  afterEach(() => jest.clearAllMocks());

  it('posts the file with the bearer token and no comment id', async () => {
    mockGetActiveToken.mockReturnValue('abc');
    mockGetApiBaseUrl.mockReturnValue('http://10.0.2.2:8000');
    const fetchMock = jest.fn().mockResolvedValue(new Response(null, { status: 201 }));
    globalThis.fetch = fetchMock;

    await uploadAttachment(7, { uri: 'file:///tmp/a.pdf', name: 'a.pdf', mimeType: 'application/pdf', size: 10 });

    expect(fetchMock).toHaveBeenCalledWith(
      'http://10.0.2.2:8000/api/issues/7/attachments/',
      expect.objectContaining({ method: 'POST', headers: { Authorization: 'Bearer abc' } }),
    );
  });

  it('throws the server error message on failure', async () => {
    mockGetActiveToken.mockReturnValue(null);
    mockGetApiBaseUrl.mockReturnValue('http://10.0.2.2:8000');
    globalThis.fetch = jest
      .fn()
      .mockResolvedValue(new Response(JSON.stringify({ file: 'The file is larger than the 10 MB limit.' }), { status: 400 }));

    await expect(
      uploadAttachment(7, { uri: 'file:///tmp/a.pdf', name: 'a.pdf', mimeType: 'application/pdf', size: 10 }),
    ).rejects.toThrow('The file is larger than the 10 MB limit.');
  });
});

describe('downloadAndShareAttachment', () => {
  afterEach(() => jest.clearAllMocks());

  it('refuses when sharing is unavailable on this device', async () => {
    mockIsAvailableAsync.mockResolvedValue(false);
    await expect(downloadAndShareAttachment(3, 'report.pdf')).rejects.toThrow('Sharing is not available on this device.');
  });

  it('downloads with the bearer token then shares the local file', async () => {
    mockIsAvailableAsync.mockResolvedValue(true);
    mockGetActiveToken.mockReturnValue('abc');
    mockGetApiBaseUrl.mockReturnValue('http://10.0.2.2:8000');
    mockDownloadFileAsync.mockResolvedValue({ uri: 'file:///cache/report.pdf' });

    await downloadAndShareAttachment(3, 'report.pdf');

    expect(mockDownloadFileAsync).toHaveBeenCalledWith(
      'http://10.0.2.2:8000/api/attachments/3/download/',
      expect.anything(),
      expect.objectContaining({ headers: { Authorization: 'Bearer abc' }, idempotent: true }),
    );
    expect(mockShareAsync).toHaveBeenCalledWith('file:///cache/report.pdf');
  });
});
