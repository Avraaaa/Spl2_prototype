import { STATUS_CODES, statusLabel } from '@datasoft/shared-api';
import { StatusBar } from 'expo-status-bar';
import { StyleSheet, Text, View } from 'react-native';

export default function Home() {
  return (
    <View style={styles.container}>
      <Text style={styles.title}>DataSoft Portal</Text>
      <Text style={styles.subtitle}>Mobile app scaffold — screens land in later tasks.</Text>
      {STATUS_CODES.map(code => (
        <Text key={code}>{statusLabel(code)}</Text>
      ))}
      <StatusBar style="auto" />
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, alignItems: 'center', justifyContent: 'center', gap: 4 },
  title: { fontSize: 20, fontWeight: '600' },
  subtitle: { color: '#666', marginBottom: 12 },
});
