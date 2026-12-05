import { useNetInfo } from '@react-native-community/netinfo';
import { StyleSheet, Text, View } from 'react-native';

export function OfflineBanner() {
  const { isConnected } = useNetInfo();
  if (isConnected !== false) return null;
  return (
    <View style={styles.banner} testID="offline-banner">
      <Text style={styles.text}>You are offline — showing the last saved data.</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  banner: { backgroundColor: '#fef3c7', paddingVertical: 8, paddingHorizontal: 16 },
  text: { color: '#92400e', fontSize: 12, textAlign: 'center' },
});
