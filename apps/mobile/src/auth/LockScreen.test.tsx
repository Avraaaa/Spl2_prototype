import { fireEvent, render, screen, waitFor } from '@testing-library/react-native';
import { LockScreen } from './LockScreen';

describe('LockScreen', () => {
  it('unlocks on success', async () => {
    const onUnlock = jest.fn().mockResolvedValue(true);
    await render(<LockScreen onUnlock={onUnlock} />);

    await fireEvent.press(screen.getByTestId('unlock-button'));

    await waitFor(() => expect(onUnlock).toHaveBeenCalled());
    expect(screen.queryByTestId('lock-screen-error')).toBeNull();
  });

  it('shows an error and lets the user try again on failure', async () => {
    const onUnlock = jest.fn().mockResolvedValue(false);
    await render(<LockScreen onUnlock={onUnlock} />);

    await fireEvent.press(screen.getByTestId('unlock-button'));

    await waitFor(() => expect(screen.getByTestId('lock-screen-error')).toBeTruthy());
  });
});
