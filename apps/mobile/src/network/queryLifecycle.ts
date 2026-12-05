import NetInfo from '@react-native-community/netinfo';
import { focusManager, onlineManager } from '@tanstack/react-query';
import { AppState, type AppStateStatus } from 'react-native';

/** TanStack Query refetches on reconnect/resume by default, but only once these two
 * event sources are wired up (phone_app.md: "refetch on resume/reconnect"). Call once. */
export function setupQueryLifecycle(): void {
  onlineManager.setEventListener(setOnline => {
    return NetInfo.addEventListener(state => setOnline(Boolean(state.isConnected)));
  });

  const onAppStateChange = (status: AppStateStatus): void => {
    focusManager.setFocused(status === 'active');
  };
  AppState.addEventListener('change', onAppStateChange);
}
