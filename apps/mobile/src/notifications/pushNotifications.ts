import * as Notifications from 'expo-notifications';
import { Platform } from 'react-native';
import type { DevicePlatform } from '@datasoft/shared-api';

// Payloads carry only an opaque issue id and generic text (phone_app.md security notes) —
// never request text, OTPs, account numbers or bank names. The app fetches tenant-scoped
// content after opening, it never trusts anything from the push body itself.
Notifications.setNotificationHandler({
  handleNotification: async () => ({
    shouldShowBanner: true,
    shouldShowList: true,
    shouldPlaySound: false,
    shouldSetBadge: false,
  }),
});

export function currentDevicePlatform(): DevicePlatform {
  return Platform.OS === 'ios' ? 'IOS' : 'ANDROID';
}

/** Requests notification permission and returns the native FCM/APNs token (sent to Django,
 * which delivers via firebase-admin directly — never through Expo's own push service),
 * or null if permission was denied. */
export async function getDeviceToken(): Promise<string | null> {
  const permission = await Notifications.requestPermissionsAsync();
  if (!permission.granted) return null;
  const token = await Notifications.getDevicePushTokenAsync();
  return token.data;
}

export type IssueNotificationData = { issueId: number };

function parseIssueId(data: unknown): number | null {
  if (!data || typeof data !== 'object') return null;
  const issueId = (data as Record<string, unknown>).issueId;
  const parsed = typeof issueId === 'string' ? Number(issueId) : issueId;
  return typeof parsed === 'number' && Number.isInteger(parsed) && parsed > 0 ? parsed : null;
}

/** Tapping a push opens that request's detail screen. Runs once for the whole app. */
export function subscribeToNotificationTaps(onOpenIssue: (issueId: number) => void): () => void {
  const subscription = Notifications.addNotificationResponseReceivedListener(response => {
    const issueId = parseIssueId(response.notification.request.content.data);
    if (issueId) onOpenIssue(issueId);
  });
  return () => subscription.remove();
}
