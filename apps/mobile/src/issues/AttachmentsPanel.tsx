import {
  attachmentKind,
  attachmentsKey,
  formatFileSize,
  useAttachments,
  validateAttachment,
  type PortalUser,
} from '@datasoft/shared-api';
import { useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { ActivityIndicator, Pressable, StyleSheet, Text, View } from 'react-native';
import { downloadAndShareAttachment, pickDocument, pickImage, uploadAttachment, type PickedFile } from './attachmentUpload';

export function AttachmentsPanel({ issueId, user }: { issueId: number; user: PortalUser }) {
  const qc = useQueryClient();
  const attachments = useAttachments(issueId);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [downloadingId, setDownloadingId] = useState<number | null>(null);

  async function upload(picked: PickedFile[]): Promise<void> {
    if (picked.length === 0) return;
    setBusy(true);
    setError(null);
    setNotice(null);
    let uploaded = 0;
    let firstError: string | null = null;
    for (const file of picked) {
      const validationError = validateAttachment(file);
      if (validationError) {
        firstError ??= `${file.name}: ${validationError}`;
        continue;
      }
      try {
        await uploadAttachment(issueId, file);
        uploaded += 1;
      } catch (err) {
        firstError ??= err instanceof Error ? err.message : 'Upload failed.';
      }
    }
    setBusy(false);
    if (uploaded > 0) {
      setNotice(`${uploaded} file${uploaded === 1 ? '' : 's'} uploaded.`);
      qc.invalidateQueries({ queryKey: attachmentsKey(issueId) });
    }
    if (firstError) setError(firstError);
  }

  async function onAddFile(): Promise<void> {
    try {
      await upload(await pickDocument());
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not open the file picker.');
    }
  }

  async function onAddPhoto(): Promise<void> {
    try {
      await upload(await pickImage());
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not open the photo library.');
    }
  }

  async function onDownload(attachmentId: number, name: string): Promise<void> {
    setDownloadingId(attachmentId);
    setError(null);
    try {
      await downloadAndShareAttachment(attachmentId, name);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Download failed.');
    } finally {
      setDownloadingId(null);
    }
  }

  return (
    <View style={styles.container} testID="attachments-panel">
      {attachments.isError && (
        <Text style={styles.error} testID="attachments-error">
          {attachments.error instanceof Error ? attachments.error.message : 'Could not load attachments.'}
        </Text>
      )}
      {attachments.data && attachments.data.length === 0 && (
        <Text style={styles.muted} testID="attachments-empty">
          No attachments yet.
        </Text>
      )}
      {(attachments.data ?? []).map(item => {
        const purged = Boolean(item.purged_at);
        return (
          <View key={item.id} style={styles.item} testID={`attachment-${item.id}`}>
            <View style={[styles.kindDot, { backgroundColor: KIND_COLORS[attachmentKind(item.original_name)] }]} />
            <View style={styles.itemInfo}>
              <Text style={styles.itemName}>{item.original_name}</Text>
              <Text style={styles.muted}>
                {formatFileSize(item.size)} · {item.uploaded_by === user.id ? 'You' : 'Someone else'}
                {' · '}
                {item.quarantine_status === 'CLEAN' ? 'Scan clean' : `Attachment ${item.quarantine_status.toLowerCase()}`}
              </Text>
              {purged && <Text style={styles.muted}>Deleted after retention period</Text>}
            </View>
            {!purged && (
              <Pressable
                style={styles.downloadButton}
                onPress={() => onDownload(item.id, item.original_name)}
                disabled={downloadingId === item.id}
                testID={`attachment-download-${item.id}`}
              >
                {downloadingId === item.id ? <ActivityIndicator size="small" /> : <Text style={styles.downloadText}>Open</Text>}
              </Pressable>
            )}
          </View>
        );
      })}

      {notice && (
        <Text style={styles.notice} testID="attachments-notice">
          {notice}
        </Text>
      )}
      {error && (
        <Text style={styles.error} testID="attachments-upload-error">
          {error}
        </Text>
      )}

      <View style={styles.actionsRow}>
        <Pressable style={styles.actionButton} onPress={onAddFile} disabled={busy} testID="attachments-add-file">
          <Text style={styles.actionText}>Add file</Text>
        </Pressable>
        <Pressable style={styles.actionButton} onPress={onAddPhoto} disabled={busy} testID="attachments-add-photo">
          <Text style={styles.actionText}>Add photo</Text>
        </Pressable>
        {busy && <ActivityIndicator size="small" testID="attachments-uploading" />}
      </View>
    </View>
  );
}

const KIND_COLORS: Record<string, string> = {
  image: '#2563eb',
  pdf: '#dc2626',
  document: '#1a56db',
  sheet: '#16a34a',
  slides: '#d97706',
  text: '#6b7280',
  archive: '#7c3aed',
  file: '#6b7280',
};

const styles = StyleSheet.create({
  container: { gap: 10 },
  item: { flexDirection: 'row', alignItems: 'center', gap: 10, borderWidth: 1, borderColor: '#e5e5e5', borderRadius: 8, padding: 10 },
  kindDot: { width: 10, height: 10, borderRadius: 5 },
  itemInfo: { flex: 1, gap: 2 },
  itemName: { fontSize: 14, fontWeight: '500' },
  muted: { fontSize: 12, color: '#888' },
  downloadButton: { borderWidth: 1, borderColor: '#1a56db', borderRadius: 6, paddingVertical: 6, paddingHorizontal: 10 },
  downloadText: { color: '#1a56db', fontWeight: '600', fontSize: 12 },
  notice: { color: '#16a34a' },
  error: { color: '#b00020' },
  actionsRow: { flexDirection: 'row', gap: 10, alignItems: 'center' },
  actionButton: { borderWidth: 1, borderColor: '#ccc', borderRadius: 8, paddingVertical: 8, paddingHorizontal: 14 },
  actionText: { fontSize: 13, fontWeight: '600', color: '#333' },
});
