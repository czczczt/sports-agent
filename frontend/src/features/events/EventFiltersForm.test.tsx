import { act, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { EventFiltersForm } from './EventFiltersForm';
import type { EventFilters } from './filters';

const empty: EventFilters = { query: '', city: '', source: '', date_from: '', date_to: '' };

beforeEach(() => vi.useFakeTimers({ shouldAdvanceTime: true }));
afterEach(() => vi.useRealTimers());

it('нет кнопки «Применить»; текст применяется один раз через 400 мс', async () => {
  const onApply = vi.fn();
  render(<EventFiltersForm initial={empty} hasFilters={false} onApply={onApply} onReset={vi.fn()} />);
  expect(screen.queryByRole('button', { name: 'Применить' })).toBeNull();

  await userEvent.type(screen.getByLabelText('Название забега'), 'Марафон', {
    advanceTimers: vi.advanceTimersByTime,
  });
  expect(onApply).not.toHaveBeenCalled();
  act(() => vi.advanceTimersByTime(400));
  expect(onApply).toHaveBeenCalledTimes(1);
  expect(onApply).toHaveBeenCalledWith({ ...empty, query: 'Марафон' });
});
