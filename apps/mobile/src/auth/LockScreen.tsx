import { useState } from 'react';
import { ActivityIndicator, Pressable, StyleSheet, Text, View } from 'react-native';

export function LockScreen({ onUnlock }: { onUnlock: () => Promise<boolean> }) {
  const [checking, setChecking] = useState(false);
  const [failed, setFailed] = useState(false);

  async function attempt(): Promise<void> {
    setChecking(true);
    setFailed(false);
    try {
      const success = await onUnlock();
      if (!success) setFailed(true);
    } finally {
      setChecking(false);
    }
  }

  return (
    <View style={styles.container} testID="lock-screen">
      <Text style={styles.title}>DataSoft Portal is locked</Text>
      <Text style={styles.subtitle}>Unlock with your device biometrics to continue.</Text>
      {failed && (
        <Text style={styles.error} testID="lock-screen-error">
          That did not work. Try again.
        </Text>
      )}
      <Pressable style={styles.button} onPress={attempt} disabled={checking} testID="unlock-button">
        {checking ? <ActivityIndicator color="#fff" /> : <Text style={styles.buttonText}>Unlock</Text>}
      </Pressable>
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, alignItems: 'center', justifyContent: 'center', padding: 24, gap: 12 },
  title: { fontSize: 20, fontWeight: '600' },
  subtitle: { color: '#666', textAlign: 'center' },
  error: { color: '#b00020' },
  button: { backgroundColor: '#1a56db', borderRadius: 8, paddingVertical: 12, paddingHorizontal: 32, marginTop: 8 },
  buttonText: { color: '#fff', fontWeight: '600' },
});
