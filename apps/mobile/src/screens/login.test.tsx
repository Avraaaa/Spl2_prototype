import { fireEvent, render, screen, waitFor } from '@testing-library/react-native';
import { router } from 'expo-router';
import { useAuth } from '../auth/AuthProvider';
import LoginScreen from '../../app/login';

jest.mock('expo-router', () => ({ router: { replace: jest.fn() } }));
jest.mock('../auth/AuthProvider', () => ({ useAuth: jest.fn() }));

const mockUseAuth = useAuth as jest.Mock;

function mockAuth(overrides: Partial<ReturnType<typeof useAuth>> = {}) {
  mockUseAuth.mockReturnValue({
    isReady: true,
    user: null,
    login: jest.fn().mockResolvedValue(undefined),
    logout: jest.fn(),
    loginError: null,
    ...overrides,
  });
}

describe('LoginScreen', () => {
  afterEach(() => jest.clearAllMocks());

  it('disables submit until both fields are filled', async () => {
    mockAuth();
    await render(<LoginScreen />);

    expect(screen.getByTestId('login-submit').props.accessibilityState?.disabled).toBe(true);

    await fireEvent.changeText(screen.getByTestId('login-username'), 'officer_a');
    await fireEvent.changeText(screen.getByTestId('login-password'), 'Secret-1!');

    expect(screen.getByTestId('login-submit').props.accessibilityState?.disabled).toBe(false);
  });

  it('logs in and navigates home on success', async () => {
    const login = jest.fn().mockResolvedValue(undefined);
    mockAuth({ login });
    await render(<LoginScreen />);

    await fireEvent.changeText(screen.getByTestId('login-username'), 'officer_a');
    await fireEvent.changeText(screen.getByTestId('login-password'), 'Secret-1!');
    await fireEvent.press(screen.getByTestId('login-submit'));

    await waitFor(() => expect(login).toHaveBeenCalledWith('officer_a', 'Secret-1!'));
    await waitFor(() => expect(router.replace).toHaveBeenCalledWith('/'));
  });

  it('shows the error message and does not navigate on failure', async () => {
    const login = jest.fn().mockRejectedValue(new Error('Invalid username or password.'));
    mockAuth({ login });
    await render(<LoginScreen />);

    await fireEvent.changeText(screen.getByTestId('login-username'), 'officer_a');
    await fireEvent.changeText(screen.getByTestId('login-password'), 'wrong');
    await fireEvent.press(screen.getByTestId('login-submit'));

    await waitFor(() => expect(screen.getByTestId('login-error')).toBeTruthy());
    expect(screen.getByTestId('login-error').props.children).toBe('Invalid username or password.');
    expect(router.replace).not.toHaveBeenCalled();
  });

  it('redirects to home if already signed in', async () => {
    mockAuth({ user: { full_name: 'Officer A' } as never });
    await render(<LoginScreen />);

    expect(router.replace).toHaveBeenCalledWith('/');
  });
});
