import { attachmentServerError } from '@datasoft/shared-api';
import { File, Paths } from 'expo-file-system';
import * as DocumentPicker from 'expo-document-picker';
import * as ImagePicker from 'expo-image-picker';
import * as Sharing from 'expo-sharing';
import { getActiveToken, getApiBaseUrl } from '../auth/apiToken';

export type PickedFile = { uri: string; name: string; mimeType: string; size: number };

export async function pickDocument(): Promise<PickedFile[]> {
  const result = await DocumentPicker.getDocumentAsync({ multiple: true, copyToCacheDirectory: true });
  if (result.canceled) return [];
  return result.assets.map(asset => ({
    uri: asset.uri,
    name: asset.name,
    mimeType: asset.mimeType ?? 'application/octet-stream',
    size: asset.size ?? 0,
  }));
}

export async function pickImage(): Promise<PickedFile[]> {
  const permission = await ImagePicker.requestMediaLibraryPermissionsAsync();
  if (!permission.granted) throw new Error('Photo library access was not granted.');
  const result = await ImagePicker.launchImageLibraryAsync({ mediaTypes: ['images'], allowsMultipleSelection: true });
  if (result.canceled) return [];
  return result.assets.map((asset, index) => ({
    uri: asset.uri,
    name: asset.fileName ?? `photo-${Date.now()}-${index}.jpg`,
    mimeType: asset.mimeType ?? 'image/jpeg',
    size: asset.fileSize ?? 0,
  }));
}

function authHeaders(): Record<string, string> {
  const token = getActiveToken();
  return token ? { Authorization: `Bearer ${token}` } : {};
}

/** Mirrors the web upload (same endpoint, same CSRF-free bearer auth), using React Native's
 * `{ uri, name, type }` FormData file shape instead of a browser `File`. */
export async function uploadAttachment(issueId: number, file: PickedFile, commentId?: number): Promise<void> {
  const form = new FormData();
  form.append('file', { uri: file.uri, name: file.name, type: file.mimeType } as unknown as Blob);
  if (commentId) form.append('comment', String(commentId));
  const response = await fetch(`${getApiBaseUrl()}/api/issues/${issueId}/attachments/`, {
    method: 'POST',
    headers: authHeaders(),
    body: form,
  });
  if (response.ok) return;
  let payload: unknown = null;
  try {
    payload = await response.json();
  } catch {
    // A proxy or server failure may return HTML; the status fallback remains useful.
  }
  throw new Error(attachmentServerError(payload, response.status));
}

/** Downloads a private, tenant-checked attachment to local cache, then hands it to the native
 * share sheet — RN cannot just link to an authenticated URL the way a browser tab can. */
export async function downloadAndShareAttachment(attachmentId: number, fileName: string): Promise<void> {
  if (!(await Sharing.isAvailableAsync())) throw new Error('Sharing is not available on this device.');
  const destination = new File(Paths.cache, fileName);
  const url = `${getApiBaseUrl()}/api/attachments/${attachmentId}/download/`;
  const downloaded = await File.downloadFileAsync(url, destination, { headers: authHeaders(), idempotent: true });
  await Sharing.shareAsync(downloaded.uri);
}
