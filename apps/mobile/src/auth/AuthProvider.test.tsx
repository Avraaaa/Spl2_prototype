import { useRegisterDeviceToken, useUnregisterDeviceToken } from '@datasoft/shared-api';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react-native';
import { Pressable, Text } from 'react-native';
import { authenticateAsync, isBiometricLockAvailable } from './biometricLock';
import { AuthProvider, useAuth } from './AuthProvider';
import { initApiClient } from './apiToken';
import { getDeviceToken } from '../notifications/pushNotifications';

jest.mock('expo-secure-store', () => {
  let stored: string | null = null;
  return {
    getItemAsync: jest.fn(async () => stored),
    setItemAsync: jest.fn(async (_key: string, value: string) => {
      stored = value;
    }),
    deleteItemAsync: jest.fn(async () => {
      stored = null;
    }),
  };
});

jest.mock('../notifications/pushNotifications', () => ({
  currentDevicePlatform: () => 'ANDROID',
  getDeviceToken: jest.fn(async () => null),
  subscribeToNotificationTaps: () => () => undefined,
}));
jest.mock('./biometricLock', () => ({
  isBiometricLockAvailable: jest.fn(async () => false),
  authenticateAsync: jest.fn(async () => true),
}));
jest.mock('@datasoft/shared-api', () => ({
  ...jest.requireActual('@datasoft/shared-api'),
  useRegisterDeviceToken: jest.fn(() => ({ mutateAsync: jest.fn() })),
  useUnregisterDeviceToken: jest.fn(() => ({ mutateAsync: jest.fn() })),
}));

const mockGetDeviceToken = getDeviceToken as jest.Mock;
const mockIsBiometricLockAvailable = isBiometricLockAvailable as jest.Mock;
const mockAuthenticateAsync = authenticateAsync as jest.Mock;
const mockUseRegisterDeviceToken = useRegisterDeviceToken as jest.Mock;
const mockUseUnregisterDeviceToken = useUnregisterDeviceToken as jest.Mock;

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } });
}

const USER = {
  id: 1,
  username: 'officer_a',
  full_name: 'Officer A',
  organization: { id: 1, name: 'Northwind Demo Bank', code: 'NWD', kind: 'BANK' },
  roles: ['ISSUE_OFFICER'],
  is_active: true,
  must_change_password: false,
  can_view_unmasked_original: false,
  credentials_pending: false,
};

function Probe() {
  const { isReady, user, login, logout, loginError, isUnlocked, unlock } = useAuth();
  return (
    <>
      <Text testID="ready">{String(isReady)}</Text>
      <Text testID="user">{user === undefined ? 'loading' : user === null ? 'anonymous' : user.full_name}</Text>
      <Text testID="error">{loginError ?? ''}</Text>
      <Text testID="unlocked">{String(isUnlocked)}</Text>
      <Pressable testID="do-login" onPress={() => login('officer_a', 'Secret-1!').catch(() => undefined)}>
        <Text>login</Text>
      </Pressable>
      <Pressable testID="do-logout" onPress={() => logout()}>
        <Text>logout</Text>
      </Pressable>
      <Pressable testID="do-unlock" onPress={() => unlock()}>
        <Text>unlock</Text>
      </Pressable>
    </>
  );
}

async function renderProbe(fetchMock: jest.Mock) {
  initApiClient({ fetch: fetchMock });
  const client = new QueryClient();
  await render(
    <QueryClientProvider client={client}>
      <AuthProvider>
        <Probe />
      </AuthProvider>
    </QueryClientProvider>,
  );
}

describe('AuthProvider', () => {
  afterEach(() => jest.clearAllMocks());

  it('starts signed out with no stored token', async () => {
    const fetchMock = jest.fn<Promise<Response>, [Request]>(async () => jsonResponse({}, 403));
    await renderProbe(fetchMock);

    await waitFor(() => expect(screen.getByTestId('user').props.children).toBe('anonymous'));
    const request = fetchMock.mock.calls[0]![0] as Request;
    expect(request.headers.get('Authorization')).toBeNull(); // no stored token to send
  });

  it('logs in, persists the token, and authenticates /auth/me with it', async () => {
    const fetchMock = jest.fn(async (request: Request) => {
      if (request.url.endsWith('/api/auth/mobile/login/')) {
        return jsonResponse({ user: USER, token: 'mobile-token-abc', expires_at: '2030-01-01T00:00:00Z' });
      }
      if (request.url.endsWith('/api/auth/me/')) {
        if (request.headers.get('Authorization') !== 'Bearer mobile-token-abc') return jsonResponse({}, 403);
        return jsonResponse(USER);
      }
      throw new Error(`Unexpected request: ${request.url}`);
    });
    await renderProbe(fetchMock);
    await waitFor(() => expect(screen.getByTestId('ready').props.children).toBe('true'));

    await fireEvent.press(screen.getByTestId('do-login'));

    await waitFor(() => expect(screen.getByTestId('user').props.children).toBe('Officer A'));
  });

  it('surfaces the server error message and stays signed out on failed login', async () => {
    const fetchMock = jest.fn(async (request: Request) => {
      if (request.url.endsWith('/api/auth/mobile/login/')) {
        return jsonResponse({ detail: 'Invalid username or password.', code: 'invalid_credentials' }, 401);
      }
      return jsonResponse({}, 403);
    });
    await renderProbe(fetchMock);
    await waitFor(() => expect(screen.getByTestId('ready').props.children).toBe('true'));

    await fireEvent.press(screen.getByTestId('do-login'));

    await waitFor(() => expect(screen.getByTestId('error').props.children).toBe('Invalid username or password.'));
    expect(screen.getByTestId('user').props.children).toBe('anonymous');
  });

  it('logs out and drops the session even if the server call fails', async () => {
    const fetchMock = jest.fn(async (request: Request) => {
      if (request.url.endsWith('/api/auth/mobile/login/')) {
        return jsonResponse({ user: USER, token: 'mobile-token-abc', expires_at: '2030-01-01T00:00:00Z' });
      }
      if (request.url.endsWith('/api/auth/me/')) {
        return request.headers.get('Authorization') === 'Bearer mobile-token-abc' ? jsonResponse(USER) : jsonResponse({}, 403);
      }
      if (request.url.endsWith('/api/auth/mobile/logout/')) {
        throw new Error('network unreachable');
      }
      throw new Error(`Unexpected request: ${request.url}`);
    });
    await renderProbe(fetchMock);
    await waitFor(() => expect(screen.getByTestId('ready').props.children).toBe('true'));
    await fireEvent.press(screen.getByTestId('do-login'));
    await waitFor(() => expect(screen.getByTestId('user').props.children).toBe('Officer A'));

    await fireEvent.press(screen.getByTestId('do-logout'));

    await waitFor(() => expect(screen.getByTestId('user').props.children).toBe('anonymous'));
  });

  it('registers the device push token once signed in, and unregisters it on logout', async () => {
    mockGetDeviceToken.mockResolvedValueOnce('fcm-token-xyz');
    const register = jest.fn().mockResolvedValue(undefined);
    const unregister = jest.fn().mockResolvedValue(undefined);
    mockUseRegisterDeviceToken.mockReturnValue({ mutateAsync: register });
    mockUseUnregisterDeviceToken.mockReturnValue({ mutateAsync: unregister });
    const fetchMock = jest.fn(async (request: Request) => {
      if (request.url.endsWith('/api/auth/mobile/login/')) {
        return jsonResponse({ user: USER, token: 'mobile-token-abc', expires_at: '2030-01-01T00:00:00Z' });
      }
      if (request.url.endsWith('/api/auth/me/')) {
        return request.headers.get('Authorization') === 'Bearer mobile-token-abc' ? jsonResponse(USER) : jsonResponse({}, 403);
      }
      if (request.url.endsWith('/api/auth/mobile/logout/')) return jsonResponse(null, 204);
      throw new Error(`Unexpected request: ${request.url}`);
    });
    await renderProbe(fetchMock);
    await waitFor(() => expect(screen.getByTestId('ready').props.children).toBe('true'));

    await fireEvent.press(screen.getByTestId('do-login'));
    await waitFor(() => expect(screen.getByTestId('user').props.children).toBe('Officer A'));
    await waitFor(() => expect(register).toHaveBeenCalledWith({ platform: 'ANDROID', token: 'fcm-token-xyz' }));

    await fireEvent.press(screen.getByTestId('do-logout'));
    await waitFor(() => expect(unregister).toHaveBeenCalledWith('fcm-token-xyz'));
  });

  it('locks a returning session behind biometrics and unlocks on success', async () => {
    mockIsBiometricLockAvailable.mockResolvedValueOnce(true);
    mockAuthenticateAsync.mockResolvedValueOnce(true);
    const fetchMock = jest.fn(async (request: Request) =>
      request.url.endsWith('/api/auth/me/') && request.headers.get('Authorization') === 'Bearer existing-token'
        ? jsonResponse(USER)
        : jsonResponse({}, 403),
    );
    initApiClient({ fetch: fetchMock });
    const { setItemAsync } = jest.requireMock('expo-secure-store');
    await setItemAsync('datasoft_mobile_token', 'existing-token');
    const client = new QueryClient();
    await render(
      <QueryClientProvider client={client}>
        <AuthProvider>
          <Probe />
        </AuthProvider>
      </QueryClientProvider>,
    );

    await waitFor(() => expect(screen.getByTestId('unlocked').props.children).toBe('false'));
    expect(screen.getByTestId('user').props.children).toBe('loading'); // /auth/me never fires while locked

    await fireEvent.press(screen.getByTestId('do-unlock'));

    await waitFor(() => expect(screen.getByTestId('unlocked').props.children).toBe('true'));
    await waitFor(() => expect(screen.getByTestId('user').props.children).toBe('Officer A'));
  });
});
