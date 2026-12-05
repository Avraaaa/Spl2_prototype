import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { Stack } from 'expo-router';
import { useState } from 'react';
import { AuthProvider } from '../src/auth/AuthProvider';
import { initApiClient } from '../src/auth/apiToken';

initApiClient();

export default function RootLayout() {
  // No persistent cache: every app relaunch starts clean (see security notes in phone_app.md).
  const [queryClient] = useState(() => new QueryClient());

  return (
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <Stack screenOptions={{ headerTitle: 'DataSoft Portal' }} />
      </AuthProvider>
    </QueryClientProvider>
  );
}
