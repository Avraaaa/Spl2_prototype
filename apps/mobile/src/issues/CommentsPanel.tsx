import { formatDateTime, useComments, usePostComment } from '@datasoft/shared-api';
import { useState } from 'react';
import { ActivityIndicator, Pressable, StyleSheet, Text, TextInput, View } from 'react-native';

export function CommentsPanel({ issueId }: { issueId: number }) {
  const comments = useComments(issueId);
  const post = usePostComment(issueId);
  const [body, setBody] = useState('');

  async function onPost(): Promise<void> {
    const text = body.trim();
    if (!text) return;
    try {
      await post.mutateAsync(text);
      setBody('');
    } catch {
      // surfaced via post.isError below
    }
  }

  return (
    <View style={styles.container} testID="comments-panel">
      {comments.isError && (
        <Text style={styles.error} testID="comments-error">
          {comments.error instanceof Error ? comments.error.message : 'Could not load comments.'}
        </Text>
      )}
      {comments.data && comments.data.length === 0 && (
        <Text style={styles.muted} testID="comments-empty">
          No comments yet.
        </Text>
      )}
      {(comments.data ?? []).map(comment => (
        <View key={comment.id} style={styles.comment} testID={`comment-${comment.id}`}>
          <Text style={styles.author}>
            {comment.author_name} <Text style={styles.muted}>· {formatDateTime(comment.created_at)}</Text>
          </Text>
          <Text style={styles.body}>{comment.body}</Text>
        </View>
      ))}

      <TextInput
        style={styles.input}
        placeholder="Add a comment"
        value={body}
        onChangeText={setBody}
        multiline
        testID="comments-input"
      />
      {post.isError && (
        <Text style={styles.error} testID="comments-post-error">
          {post.error instanceof Error ? post.error.message : 'Could not post this comment.'}
        </Text>
      )}
      <Pressable
        style={[styles.submit, (post.isPending || !body.trim()) && styles.submitDisabled]}
        onPress={onPost}
        disabled={post.isPending || !body.trim()}
        testID="comments-submit"
      >
        {post.isPending ? <ActivityIndicator color="#fff" /> : <Text style={styles.submitText}>Post comment</Text>}
      </Pressable>
    </View>
  );
}

const styles = StyleSheet.create({
  container: { gap: 10 },
  comment: { borderWidth: 1, borderColor: '#e5e5e5', borderRadius: 8, padding: 10, gap: 2 },
  author: { fontWeight: '600', fontSize: 13 },
  body: { fontSize: 14, color: '#222' },
  muted: { fontSize: 12, color: '#888', fontWeight: '400' },
  error: { color: '#b00020' },
  input: { borderWidth: 1, borderColor: '#ccc', borderRadius: 8, padding: 10, fontSize: 14, minHeight: 60, textAlignVertical: 'top' },
  submit: { backgroundColor: '#1a56db', borderRadius: 8, paddingVertical: 10, alignItems: 'center' },
  submitDisabled: { opacity: 0.5 },
  submitText: { color: '#fff', fontWeight: '600' },
});
