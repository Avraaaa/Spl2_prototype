import * as Notifications from 'expo-notifications';
import { currentDevicePlatform, getDeviceToken, subscribeToNotificationTaps } from './pushNotifications';

jest.mock('expo-notifications', () => ({
  setNotificationHandler: jest.fn(),
  requestPermissionsAsync: jest.fn(),
  getDevicePushTokenAsync: jest.fn(),
  addNotificationResponseReceivedListener: jest.fn(),
}));
jest.mock('react-native', () => ({ Platform: { OS: 'android' } }));

const mockRequestPermissionsAsync = Notifications.requestPermissionsAsync as jest.Mock;
const mockGetDevicePushTokenAsync = Notifications.getDevicePushTokenAsync as jest.Mock;
const mockAddNotificationResponseReceivedListener = Notifications.addNotificationResponseReceivedListener as jest.Mock;

describe('currentDevicePlatform', () => {
  it('reports ANDROID on this platform', () => {
    expect(currentDevicePlatform()).toBe('ANDROID');
  });
});

describe('getDeviceToken', () => {
  afterEach(() => jest.clearAllMocks());

  it('returns null when permission is denied', async () => {
    mockRequestPermissionsAsync.mockResolvedValue({ granted: false });
    expect(await getDeviceToken()).toBeNull();
    expect(mockGetDevicePushTokenAsync).not.toHaveBeenCalled();
  });

  it('returns the native token when permission is granted', async () => {
    mockRequestPermissionsAsync.mockResolvedValue({ granted: true });
    mockGetDevicePushTokenAsync.mockResolvedValue({ type: 'android', data: 'fcm-token-abc' });
    expect(await getDeviceToken()).toBe('fcm-token-abc');
  });
});

describe('subscribeToNotificationTaps', () => {
  afterEach(() => jest.clearAllMocks());

  it('opens the issue when the payload carries a valid id', () => {
    let registered: (event: unknown) => void = () => undefined;
    mockAddNotificationResponseReceivedListener.mockImplementation(listener => {
      registered = listener;
      return { remove: jest.fn() };
    });
    const onOpenIssue = jest.fn();
    subscribeToNotificationTaps(onOpenIssue);

    registered({ notification: { request: { content: { data: { issueId: 42 } } } } });
    expect(onOpenIssue).toHaveBeenCalledWith(42);
  });

  it('ignores a payload with no valid issue id', () => {
    let registered: (event: unknown) => void = () => undefined;
    mockAddNotificationResponseReceivedListener.mockImplementation(listener => {
      registered = listener;
      return { remove: jest.fn() };
    });
    const onOpenIssue = jest.fn();
    subscribeToNotificationTaps(onOpenIssue);

    registered({ notification: { request: { content: { data: { issueId: 'not-a-number' } } } } });
    registered({ notification: { request: { content: { data: {} } } } });
    expect(onOpenIssue).not.toHaveBeenCalled();
  });
});
