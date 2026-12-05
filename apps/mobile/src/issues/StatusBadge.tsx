import { statusLabel, statusTone } from '@datasoft/shared-api';
import { StyleSheet, Text, View } from 'react-native';
import { TONE_COLORS } from './statusColors';

export function StatusBadge({ status }: { status: string | undefined }) {
  const code = status ?? '';
  return (
    <View style={[styles.badge, { backgroundColor: TONE_COLORS[statusTone(code)] }]}>
      <Text style={styles.text}>{statusLabel(code)}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  badge: { borderRadius: 999, paddingVertical: 4, paddingHorizontal: 10 },
  text: { color: '#fff', fontSize: 12, fontWeight: '600' },
});
