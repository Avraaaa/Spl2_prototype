import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { Stack } from 'expo-router';
import { useState } from 'react';

export default function RootLayout() {
  // No persistent cache: every app relaunch starts clean (see security notes in phone_app.md).
  const [queryClient] = useState(() => new QueryClient());

  return (
    <QueryClientProvider client={queryClient}>
      <Stack screenOptions={{ headerTitle: 'DataSoft Portal' }} />
    </QueryClientProvider>
  );
}
