import * as LocalAuthentication from 'expo-local-authentication';
import { authenticateAsync, isBiometricLockAvailable } from './biometricLock';

jest.mock('expo-local-authentication', () => ({
  hasHardwareAsync: jest.fn(),
  isEnrolledAsync: jest.fn(),
  authenticateAsync: jest.fn(),
}));

const mockHasHardwareAsync = LocalAuthentication.hasHardwareAsync as jest.Mock;
const mockIsEnrolledAsync = LocalAuthentication.isEnrolledAsync as jest.Mock;
const mockAuthenticateAsync = LocalAuthentication.authenticateAsync as jest.Mock;

describe('isBiometricLockAvailable', () => {
  afterEach(() => jest.clearAllMocks());

  it('is true only when hardware exists and biometrics are enrolled', async () => {
    mockHasHardwareAsync.mockResolvedValue(true);
    mockIsEnrolledAsync.mockResolvedValue(true);
    expect(await isBiometricLockAvailable()).toBe(true);
  });

  it('is false when hardware exists but nothing is enrolled', async () => {
    mockHasHardwareAsync.mockResolvedValue(true);
    mockIsEnrolledAsync.mockResolvedValue(false);
    expect(await isBiometricLockAvailable()).toBe(false);
  });

  it('is false when there is no hardware at all', async () => {
    mockHasHardwareAsync.mockResolvedValue(false);
    mockIsEnrolledAsync.mockResolvedValue(true);
    expect(await isBiometricLockAvailable()).toBe(false);
  });
});

describe('authenticateAsync', () => {
  afterEach(() => jest.clearAllMocks());

  it('resolves true on success', async () => {
    mockAuthenticateAsync.mockResolvedValue({ success: true });
    expect(await authenticateAsync()).toBe(true);
  });

  it('resolves false on failure', async () => {
    mockAuthenticateAsync.mockResolvedValue({ success: false, error: 'user_cancel' });
    expect(await authenticateAsync()).toBe(false);
  });
});
