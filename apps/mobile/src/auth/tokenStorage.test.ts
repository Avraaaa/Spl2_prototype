import * as SecureStore from 'expo-secure-store';
import { clearToken, loadToken, saveToken } from './tokenStorage';

jest.mock('expo-secure-store', () => ({
  getItemAsync: jest.fn(),
  setItemAsync: jest.fn(),
  deleteItemAsync: jest.fn(),
}));

const KEY = 'datasoft_mobile_token';

describe('tokenStorage', () => {
  afterEach(() => jest.clearAllMocks());

  it('reads the token under the fixed key', async () => {
    (SecureStore.getItemAsync as jest.Mock).mockResolvedValue('abc');
    expect(await loadToken()).toBe('abc');
    expect(SecureStore.getItemAsync).toHaveBeenCalledWith(KEY);
  });

  it('writes the token under the fixed key', async () => {
    await saveToken('xyz');
    expect(SecureStore.setItemAsync).toHaveBeenCalledWith(KEY, 'xyz');
  });

  it('deletes the token', async () => {
    await clearToken();
    expect(SecureStore.deleteItemAsync).toHaveBeenCalledWith(KEY);
  });
});
