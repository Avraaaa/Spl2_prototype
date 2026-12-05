import { formatDate, priorityLabel, STATUS_CODES, statusLabel, typeLabel, useIssues } from '@datasoft/shared-api';
import { router } from 'expo-router';
import { usePreventScreenCapture } from 'expo-screen-capture';
import { useState } from 'react';
import { ActivityIndicator, FlatList, Pressable, StyleSheet, Text, TextInput, View } from 'react-native';
import { useRequireAuth } from '../../src/auth/AuthProvider';
import { StatusBadge } from '../../src/issues/StatusBadge';

const STATUS_FILTERS = ['', ...STATUS_CODES];

export default function IssueListScreen() {
  usePreventScreenCapture(); // FLAG_SECURE: request titles/references are client data (phone_app.md security notes)
  const { isReady, user } = useRequireAuth();
  const [search, setSearch] = useState('');
  const [status, setStatus] = useState('');
  const issues = useIssues({ search, status }, isReady && Boolean(user));

  if (!isReady || user === undefined) {
    return (
      <View style={styles.center} testID="issues-loading">
        <ActivityIndicator />
      </View>
    );
  }
  if (!user) return null; // redirecting to /login

  return (
    <View style={styles.container} testID="issues-screen">
      <TextInput
        style={styles.search}
        placeholder="Search title or reference"
        value={search}
        onChangeText={setSearch}
        testID="issues-search"
      />
      <FlatList
        horizontal
        data={STATUS_FILTERS}
        keyExtractor={code => code || 'all'}
        contentContainerStyle={styles.filterRow}
        showsHorizontalScrollIndicator={false}
        renderItem={({ item: code }) => (
          <Pressable
            onPress={() => setStatus(code)}
            style={[styles.chip, status === code && styles.chipActive]}
            testID={`status-filter-${code || 'all'}`}
          >
            <Text style={[styles.chipText, status === code && styles.chipTextActive]}>
              {code ? statusLabel(code) : 'All'}
            </Text>
          </Pressable>
        )}
      />
      {issues.isPending && <ActivityIndicator style={styles.spacer} testID="issues-list-loading" />}
      {issues.isError && (
        <Text style={styles.error} testID="issues-error">
          {issues.error instanceof Error ? issues.error.message : 'Could not load requests.'}
        </Text>
      )}
      {issues.data && issues.data.length === 0 && (
        <Text style={styles.empty} testID="issues-empty">
          No requests match these filters.
        </Text>
      )}
      <FlatList
        data={issues.data ?? []}
        keyExtractor={issue => String(issue.id)}
        renderItem={({ item: issue }) => (
          <Pressable
            style={styles.card}
            onPress={() => router.push(`/issues/${issue.id}`)}
            testID={`issue-card-${issue.id}`}
          >
            <View style={styles.cardHeader}>
              <Text style={styles.reference}>{issue.reference ?? 'Draft'}</Text>
              <StatusBadge status={issue.status} />
            </View>
            <Text style={styles.title}>{issue.title || 'Untitled draft'}</Text>
            <Text style={styles.meta}>
              {typeLabel(issue.request_type)} · {priorityLabel(issue.priority)} · {formatDate(issue.created_at)}
            </Text>
          </Pressable>
        )}
      />
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, padding: 16, gap: 12 },
  center: { flex: 1, alignItems: 'center', justifyContent: 'center' },
  search: { borderWidth: 1, borderColor: '#ccc', borderRadius: 8, padding: 10, fontSize: 15 },
  filterRow: { gap: 8 },
  chip: { borderWidth: 1, borderColor: '#ccc', borderRadius: 999, paddingVertical: 6, paddingHorizontal: 12 },
  chipActive: { backgroundColor: '#1a56db', borderColor: '#1a56db' },
  chipText: { fontSize: 13, color: '#333' },
  chipTextActive: { color: '#fff' },
  spacer: { marginTop: 8 },
  error: { color: '#b00020' },
  empty: { color: '#666', textAlign: 'center', marginTop: 24 },
  card: { borderWidth: 1, borderColor: '#e5e5e5', borderRadius: 10, padding: 12, marginBottom: 10, gap: 4 },
  cardHeader: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' },
  reference: { fontWeight: '600', color: '#1a56db' },
  title: { fontSize: 15, fontWeight: '500' },
  meta: { fontSize: 12, color: '#666' },
});
