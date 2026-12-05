import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { router, Stack } from 'expo-router';
import { useEffect, useState, type ReactNode } from 'react';
import { AuthProvider, useAuth } from '../src/auth/AuthProvider';
import { initApiClient } from '../src/auth/apiToken';
import { LockScreen } from '../src/auth/LockScreen';
import { OfflineBanner } from '../src/network/OfflineBanner';
import { setupQueryLifecycle } from '../src/network/queryLifecycle';
import { subscribeToNotificationTaps } from '../src/notifications/pushNotifications';

initApiClient();
setupQueryLifecycle();

function Gate({ children }: { children: ReactNode }) {
  const { isReady, user, isUnlocked, unlock } = useAuth();

  useEffect(() => subscribeToNotificationTaps(issueId => router.push(`/issues/${issueId}`)), []);

  if (isReady && user && !isUnlocked) {
    return <LockScreen onUnlock={unlock} />;
  }
  return <>{children}</>;
}

export default function RootLayout() {
  // No persistent cache: every app relaunch starts clean (see security notes in phone_app.md).
  const [queryClient] = useState(() => new QueryClient());

  return (
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <Gate>
          <OfflineBanner />
          <Stack screenOptions={{ headerTitle: 'DataSoft Portal' }} />
        </Gate>
      </AuthProvider>
    </QueryClientProvider>
  );
}
