import {
  availableActions,
  WORKFLOW_ACTION_LABELS,
  useWorkflowAction,
  useWorkflowAssignees,
  type Action,
  type PortalUser,
  type components,
} from '@datasoft/shared-api';
import { useState } from 'react';
import { ActivityIndicator, Pressable, StyleSheet, Switch, Text, TextInput, View } from 'react-native';

type Issue = components['schemas']['Issue'];

const SUPPORTED = new Set<Action>(['accept', 'reject', 'assign', 'deliver', 'verify']);

export function WorkflowActions({ issue, user }: { issue: Issue; user: PortalUser }) {
  const actions = availableActions(issue, user).filter(item => SUPPORTED.has(item));
  const [choice, setChoice] = useState<Action | null>(null);
  const action = (choice && actions.includes(choice) ? choice : actions[0]) as
    | 'accept'
    | 'reject'
    | 'assign'
    | 'deliver'
    | 'verify'
    | undefined;

  const [date, setDate] = useState(issue.tentative_delivery_date ?? '');
  const [later, setLater] = useState(issue.tentative_delivery_later ?? false);
  const [reason, setReason] = useState('');
  const [comment, setComment] = useState('');
  const [assignee, setAssignee] = useState<number | null>(issue.assignee ?? null);
  const [note, setNote] = useState('');
  const [deployment, setDeployment] = useState('');

  const assignees = useWorkflowAssignees(action === 'assign');
  const mutation = useWorkflowAction();

  if (!action) return null;
  if (issue.version === undefined) {
    return (
      <Text style={styles.error} testID="workflow-version-missing">
        Request version is unavailable. Reload this request.
      </Text>
    );
  }
  const version = issue.version;

  async function onSubmit(): Promise<void> {
    try {
      switch (action) {
        case 'accept':
          await mutation.mutateAsync({
            action,
            id: issue.id,
            version,
            comment,
            tentativeDeliveryDate: later ? null : date || null,
            tentativeDeliveryLater: later,
          });
          break;
        case 'reject':
          await mutation.mutateAsync({ action, id: issue.id, version, comment, reason });
          break;
        case 'assign':
          if (assignee == null) return;
          await mutation.mutateAsync({ action, id: issue.id, version, comment, assignee });
          break;
        case 'deliver':
          await mutation.mutateAsync({ action, id: issue.id, version, comment, deliveryNote: note, deploymentDetails: deployment });
          break;
        case 'verify':
          await mutation.mutateAsync({ action, id: issue.id, version, comment });
          break;
      }
      setReason('');
      setNote('');
      setDeployment('');
      setComment('');
    } catch {
      // surfaced via mutation.isError below
    }
  }

  const disabled =
    mutation.isPending ||
    (action === 'reject' && !reason.trim()) ||
    (action === 'assign' && assignee == null) ||
    (action === 'deliver' && (!note.trim() || !deployment.trim()));

  return (
    <View style={styles.container} testID="workflow-actions">
      <Text style={styles.sectionTitle}>Actions</Text>
      {actions.length > 1 && (
        <View style={styles.choiceRow}>
          {actions.map(item => (
            <Pressable
              key={item}
              onPress={() => setChoice(item)}
              style={[styles.chip, item === action && styles.chipActive]}
              testID={`workflow-choice-${item}`}
            >
              <Text style={[styles.chipText, item === action && styles.chipTextActive]}>{WORKFLOW_ACTION_LABELS[item]}</Text>
            </Pressable>
          ))}
        </View>
      )}

      {action === 'accept' && (
        <>
          <TextInput
            style={styles.input}
            placeholder="Tentative delivery date (YYYY-MM-DD)"
            value={date}
            editable={!later}
            onChangeText={setDate}
            testID="workflow-date"
          />
          <View style={styles.switchRow}>
            <Text>To be provided later</Text>
            <Switch value={later} onValueChange={setLater} testID="workflow-later-switch" />
          </View>
        </>
      )}

      {action === 'reject' && (
        <TextInput
          style={styles.textarea}
          placeholder="Reason"
          value={reason}
          onChangeText={setReason}
          multiline
          testID="workflow-reason"
        />
      )}

      {action === 'assign' && (
        <View style={styles.assigneeList} testID="workflow-assignee-list">
          {(assignees.data ?? []).map(candidate => (
            <Pressable
              key={candidate.id}
              onPress={() => setAssignee(candidate.id)}
              style={[styles.chip, assignee === candidate.id && styles.chipActive]}
              testID={`workflow-assignee-${candidate.id}`}
            >
              <Text style={[styles.chipText, assignee === candidate.id && styles.chipTextActive]}>
                {candidate.full_name}
              </Text>
            </Pressable>
          ))}
          {assignees.isError && (
            <Text style={styles.error} testID="workflow-assignee-error">
              Could not load the assignee list.
            </Text>
          )}
        </View>
      )}

      {action === 'deliver' && (
        <>
          <TextInput
            style={styles.textarea}
            placeholder="What changed"
            value={note}
            onChangeText={setNote}
            multiline
            testID="workflow-note"
          />
          <TextInput
            style={styles.textarea}
            placeholder="Version or deployment details"
            value={deployment}
            onChangeText={setDeployment}
            multiline
            testID="workflow-deployment"
          />
        </>
      )}

      {action === 'verify' && (
        <View style={styles.verifyInfo} testID="workflow-verify-info">
          <Text style={styles.sectionLabel}>Agreed acceptance criteria</Text>
          <Text style={styles.body}>{issue.acceptance_criteria || 'No acceptance criteria were provided.'}</Text>
          <Text style={styles.sectionLabel}>Delivery note</Text>
          <Text style={styles.body}>{issue.delivery_note || 'No delivery note is available.'}</Text>
        </View>
      )}

      <TextInput
        style={styles.textarea}
        placeholder="Comment (optional)"
        value={comment}
        onChangeText={setComment}
        multiline
        testID="workflow-comment"
      />

      {mutation.isError && (
        <Text style={styles.error} testID="workflow-error">
          {mutation.error instanceof Error ? mutation.error.message : 'Action failed.'}
        </Text>
      )}

      <Pressable
        style={[styles.submit, disabled ? styles.submitDisabled : null]}
        onPress={onSubmit}
        disabled={disabled}
        testID="workflow-submit"
      >
        {mutation.isPending ? <ActivityIndicator color="#fff" /> : <Text style={styles.submitText}>{WORKFLOW_ACTION_LABELS[action]}</Text>}
      </Pressable>
    </View>
  );
}

const styles = StyleSheet.create({
  container: { gap: 10, marginBottom: 20 },
  sectionTitle: { fontSize: 15, fontWeight: '600' },
  choiceRow: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  chip: { borderWidth: 1, borderColor: '#ccc', borderRadius: 999, paddingVertical: 6, paddingHorizontal: 12 },
  chipActive: { backgroundColor: '#1a56db', borderColor: '#1a56db' },
  chipText: { fontSize: 13, color: '#333' },
  chipTextActive: { color: '#fff' },
  input: { borderWidth: 1, borderColor: '#ccc', borderRadius: 8, padding: 10, fontSize: 14 },
  textarea: { borderWidth: 1, borderColor: '#ccc', borderRadius: 8, padding: 10, fontSize: 14, minHeight: 60, textAlignVertical: 'top' },
  switchRow: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' },
  assigneeList: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  verifyInfo: { gap: 4, backgroundColor: '#f3f6fd', borderRadius: 8, padding: 10 },
  sectionLabel: { fontWeight: '600', fontSize: 13 },
  body: { fontSize: 13, color: '#333' },
  error: { color: '#b00020' },
  submit: { backgroundColor: '#1a56db', borderRadius: 8, paddingVertical: 12, alignItems: 'center' },
  submitDisabled: { opacity: 0.5 },
  submitText: { color: '#fff', fontWeight: '600' },
});
