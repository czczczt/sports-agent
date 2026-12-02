import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { useState } from 'react';
import { expect, it } from 'vitest';
import { Segmented } from './Segmented';

const OPTIONS = [
  { value: 'a', label: 'Все' },
  { value: 'b', label: 'Мужчины' },
  { value: 'c', label: 'Женщины' },
] as const;

function Demo() {
  const [value, setValue] = useState<'a' | 'b' | 'c'>('a');
  return <Segmented aria-label="Пол" options={OPTIONS} value={value} onChange={setValue} />;
}

it('стрелки переключают выбранный пункт по кругу, roving tabindex', async () => {
  render(<Demo />);
  const first = screen.getByRole('radio', { name: 'Все' });
  first.focus();
  await userEvent.keyboard('{ArrowRight}');
  expect(screen.getByRole('radio', { name: 'Мужчины' }).getAttribute('aria-checked')).toBe('true');
  expect(first.getAttribute('tabindex')).toBe('-1');
  await userEvent.keyboard('{ArrowLeft}{ArrowLeft}');
  expect(screen.getByRole('radio', { name: 'Женщины' }).getAttribute('aria-checked')).toBe('true');
});
