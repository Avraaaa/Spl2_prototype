import { router } from 'expo-router';
import { useState } from 'react';
import { ActivityIndicator, Pressable, StyleSheet, Text, View } from 'react-native';
import { useAuth, useRequireAuth } from '../src/auth/AuthProvider';

export default function Home() {
  const { isReady, user } = useRequireAuth();
  const { logout } = useAuth();
  const [signingOut, setSigningOut] = useState(false);

  if (!isReady || user === undefined) {
    return (
      <View style={styles.container} testID="home-loading">
        <ActivityIndicator />
      </View>
    );
  }
  if (!user) return null; // redirecting to /login

  async function onSignOut(): Promise<void> {
    setSigningOut(true);
    try {
      await logout();
    } finally {
      setSigningOut(false);
    }
  }

  return (
    <View style={styles.container} testID="home-screen">
      <Text style={styles.title}>Welcome, {user.full_name}</Text>
      <Text style={styles.subtitle}>{user.organization.name}</Text>
      <Pressable style={styles.primaryButton} onPress={() => router.push('/issues')} testID="view-requests-button">
        <Text style={styles.primaryButtonText}>View requests</Text>
      </Pressable>
      <Pressable style={styles.button} onPress={onSignOut} disabled={signingOut} testID="logout-button">
        {signingOut ? <ActivityIndicator color="#1a56db" /> : <Text style={styles.buttonText}>Sign out</Text>}
      </Pressable>
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, alignItems: 'center', justifyContent: 'center', gap: 4, padding: 24 },
  title: { fontSize: 20, fontWeight: '600' },
  subtitle: { color: '#666', marginBottom: 12 },
  primaryButton: { backgroundColor: '#1a56db', borderRadius: 8, paddingVertical: 12, paddingHorizontal: 24, marginTop: 8 },
  primaryButtonText: { color: '#fff', fontWeight: '600' },
  button: { borderWidth: 1, borderColor: '#1a56db', borderRadius: 8, paddingVertical: 10, paddingHorizontal: 18, marginTop: 12 },
  buttonText: { color: '#1a56db', fontWeight: '600' },
});
