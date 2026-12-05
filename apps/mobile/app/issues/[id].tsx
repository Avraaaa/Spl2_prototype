import {
  eventLines,
  eventTitle,
  formatDateTime,
  priorityLabel,
  typeLabel,
  useIssue,
  type components,
} from '@datasoft/shared-api';
import { useLocalSearchParams } from 'expo-router';
import { usePreventScreenCapture } from 'expo-screen-capture';
import type { ReactNode } from 'react';
import { ActivityIndicator, ScrollView, StyleSheet, Text, View } from 'react-native';
import { useRequireAuth } from '../../src/auth/AuthProvider';
import { AttachmentsPanel } from '../../src/issues/AttachmentsPanel';
import { CommentsPanel } from '../../src/issues/CommentsPanel';
import { StatusBadge } from '../../src/issues/StatusBadge';
import { WorkflowActions } from '../../src/issues/WorkflowActions';

type Issue = components['schemas']['Issue'];
type IssueEvent = components['schemas']['IssueEvent'];

function Center({ children, testID }: { children: ReactNode; testID?: string }) {
  return (
    <View style={styles.center} testID={testID}>
      {children}
    </View>
  );
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <View style={styles.section}>
      <Text style={styles.sectionTitle}>{title}</Text>
      {children}
    </View>
  );
}

function Fact({ label, value }: { label: string; value: string }) {
  return (
    <View style={styles.fact}>
      <Text style={styles.factLabel}>{label}</Text>
      <Text style={styles.factValue}>{value}</Text>
    </View>
  );
}

function TimelineItem({ event }: { event: IssueEvent }) {
  return (
    <View style={styles.timelineItem}>
      <Text style={styles.timelineTitle}>{eventTitle(event)}</Text>
      <Text style={styles.muted}>
        {event.actor_name} · {formatDateTime(event.created_at)}
      </Text>
      {eventLines(event).map(line => (
        <Text key={line} style={styles.timelineLine}>
          {line}
        </Text>
      ))}
    </View>
  );
}

function DeliveryInfo({ row }: { row: Issue }) {
  const tentative = row.tentative_delivery_date ?? (row.tentative_delivery_later ? 'To be provided later' : 'Not set');
  return (
    <Section title="Delivery info">
      <Fact label="Tentative delivery" value={tentative} />
      <Fact label="Actual delivery" value={row.actual_delivery_at ? formatDateTime(row.actual_delivery_at) : 'Not yet'} />
      <Fact label="Assigned to" value={row.assignee_name ?? 'Not assigned'} />
      <Fact label="Last status update" value={row.last_status_at ? formatDateTime(row.last_status_at) : 'Not yet'} />
    </Section>
  );
}

export default function IssueDetailScreen() {
  usePreventScreenCapture(); // FLAG_SECURE: requests carry client data (phone_app.md security notes)
  const { isReady, user } = useRequireAuth();
  const { id } = useLocalSearchParams<{ id: string }>();
  const issue = useIssue(Number(id));

  if (!isReady || user === undefined) {
    return (
      <Center testID="issue-loading">
        <ActivityIndicator />
      </Center>
    );
  }
  if (!user) return null; // redirecting to /login

  if (issue.isPending) {
    return (
      <Center testID="issue-loading">
        <ActivityIndicator />
      </Center>
    );
  }
  if (issue.isError || !issue.data) {
    return (
      <Center>
        <Text style={styles.error} testID="issue-error">
          {issue.error instanceof Error ? issue.error.message : 'Request unavailable'}
        </Text>
      </Center>
    );
  }

  const row = issue.data;

  return (
    <ScrollView style={styles.container} testID="issue-detail-screen">
      <View style={styles.headerRow}>
        <Text style={styles.reference}>{row.reference ?? 'Draft'}</Text>
        <StatusBadge status={row.status} />
      </View>
      <Text style={styles.title}>{row.title || 'Untitled draft'}</Text>
      <Text style={styles.meta}>
        {typeLabel(row.request_type)} · {priorityLabel(row.priority)} · {row.organization_name}
      </Text>

      <WorkflowActions issue={row} user={user} />

      <Section title="Description">
        <Text style={styles.body}>{row.description || 'No description yet.'}</Text>
      </Section>

      {row.request_type === 'BUG' && (
        <Section title="Bug details">
          <Fact label="Environment" value={row.environment || '—'} />
          <Fact label="Steps to reproduce" value={row.steps_to_reproduce || '—'} />
          <Fact label="Expected result" value={row.expected_result || '—'} />
          <Fact label="Actual result" value={row.actual_result || '—'} />
        </Section>
      )}

      <DeliveryInfo row={row} />

      <Section title="Timeline">
        {row.events.length === 0 ? (
          <Text style={styles.muted} testID="issue-timeline-empty">
            No events yet.
          </Text>
        ) : (
          row.events.map(event => <TimelineItem key={event.id} event={event} />)
        )}
      </Section>

      <Section title="Attachments">
        <AttachmentsPanel issueId={row.id} user={user} />
      </Section>

      <Section title="Comments">
        <CommentsPanel issueId={row.id} />
      </Section>
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, padding: 16 },
  center: { flex: 1, alignItems: 'center', justifyContent: 'center' },
  error: { color: '#b00020' },
  headerRow: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' },
  reference: { fontWeight: '600', color: '#1a56db', fontSize: 16 },
  title: { fontSize: 18, fontWeight: '600', marginTop: 4 },
  meta: { fontSize: 13, color: '#666', marginTop: 2, marginBottom: 16 },
  body: { fontSize: 14, color: '#222' },
  section: { marginBottom: 20, gap: 8 },
  sectionTitle: { fontSize: 15, fontWeight: '600', marginBottom: 2 },
  fact: { gap: 2 },
  factLabel: { fontSize: 12, color: '#888' },
  factValue: { fontSize: 14, color: '#222' },
  muted: { fontSize: 12, color: '#888' },
  timelineItem: { borderLeftWidth: 2, borderLeftColor: '#e5e5e5', paddingLeft: 10, marginBottom: 12, gap: 2 },
  timelineTitle: { fontWeight: '600', fontSize: 14 },
  timelineLine: { fontSize: 13, color: '#444' },
});
