import * as LocalAuthentication from 'expo-local-authentication';

/** Only a returning session (a token already in Keystore) is gated — a fresh interactive
 * login already proved identity moments ago via the password. */
export async function isBiometricLockAvailable(): Promise<boolean> {
  const [hasHardware, isEnrolled] = await Promise.all([
    LocalAuthentication.hasHardwareAsync(),
    LocalAuthentication.isEnrolledAsync(),
  ]);
  return hasHardware && isEnrolled;
}

export async function authenticateAsync(): Promise<boolean> {
  const result = await LocalAuthentication.authenticateAsync({
    promptMessage: 'Unlock DataSoft Portal',
    cancelLabel: 'Cancel',
  });
  return result.success;
}
