import NetInfo from '@react-native-community/netinfo';
import { onlineManager } from '@tanstack/react-query';
import { AppState } from 'react-native';
import { setupQueryLifecycle } from './queryLifecycle';

jest.mock('@react-native-community/netinfo', () => ({ default: { addEventListener: jest.fn() } }).default);

describe('setupQueryLifecycle', () => {
  afterEach(() => jest.clearAllMocks());

  it('wires NetInfo connectivity changes into the query online manager', () => {
    let registered: (state: { isConnected: boolean | null }) => void = () => undefined;
    (NetInfo.addEventListener as jest.Mock).mockImplementation(listener => {
      registered = listener;
      return jest.fn();
    });

    setupQueryLifecycle();
    expect(NetInfo.addEventListener).toHaveBeenCalled();

    registered({ isConnected: false });
    expect(onlineManager.isOnline()).toBe(false);
    registered({ isConnected: true });
    expect(onlineManager.isOnline()).toBe(true);
  });

  it('registers an AppState listener for focus-driven refetching', () => {
    const addEventListenerSpy = jest.spyOn(AppState, 'addEventListener');
    setupQueryLifecycle();
    expect(addEventListenerSpy).toHaveBeenCalledWith('change', expect.any(Function));
  });
});
