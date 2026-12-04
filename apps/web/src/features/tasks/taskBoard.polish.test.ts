import { describe, expect, it } from 'vitest';
import { shouldMoveTask } from './taskBoard.helpers';

describe('task board drop behavior', () => {
  it('skips moves when a task is dropped into its current column', () => {
    expect(shouldMoveTask('todo', 'todo')).toBe(false);
    expect(shouldMoveTask('in_progress', 'done')).toBe(true);
  });
});
