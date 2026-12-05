import { useMutation } from '@tanstack/react-query';
import { errorMessage } from './authHooks';
import { getApiClient } from './client';

export type DevicePlatform = 'ANDROID' | 'IOS';

export function useRegisterDeviceToken() {
  return useMutation({
    mutationFn: async (input: { platform: DevicePlatform; token: string }) => {
      const { error, response } = await getApiClient().POST('/api/auth/mobile/device-token/', { body: input });
      if (!response.ok) throw new Error(errorMessage(error, 'Could not register for push notifications.'));
    },
  });
}

export function useUnregisterDeviceToken() {
  return useMutation({
    mutationFn: async (token: string) => {
      // drf-spectacular does not emit a request body for DELETE operations, so the generated
      // type says this endpoint takes none — even though the server reads one (see
      // DeviceTokenView.delete). The `as never` only bypasses that generator gap.
      const { response } = await getApiClient().DELETE('/api/auth/mobile/device-token/', {
        body: { token },
      } as never);
      if (!response.ok) throw new Error('Could not unregister this device.');
    },
  });
}
