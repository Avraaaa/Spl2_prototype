import { useNetInfo } from '@react-native-community/netinfo';
import { render, screen } from '@testing-library/react-native';
import { OfflineBanner } from './OfflineBanner';

jest.mock('@react-native-community/netinfo', () => ({ useNetInfo: jest.fn() }));

const mockUseNetInfo = useNetInfo as jest.Mock;

describe('OfflineBanner', () => {
  afterEach(() => jest.clearAllMocks());

  it('renders nothing while connected', async () => {
    mockUseNetInfo.mockReturnValue({ isConnected: true });
    await render(<OfflineBanner />);
    expect(screen.queryByTestId('offline-banner')).toBeNull();
  });

  it('renders nothing while connectivity is still unknown', async () => {
    mockUseNetInfo.mockReturnValue({ isConnected: null });
    await render(<OfflineBanner />);
    expect(screen.queryByTestId('offline-banner')).toBeNull();
  });

  it('shows the banner when offline', async () => {
    mockUseNetInfo.mockReturnValue({ isConnected: false });
    await render(<OfflineBanner />);
    expect(screen.getByTestId('offline-banner')).toBeTruthy();
  });
});
