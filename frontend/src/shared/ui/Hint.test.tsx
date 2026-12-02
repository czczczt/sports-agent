import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, expect, it } from 'vitest';
import { Hint } from './Hint';

beforeEach(() => window.localStorage.clear());

it('открывается кликом, закрывается по Esc, запоминает показ', async () => {
  render(
    <Hint label="Как считается" storageKey="hint-test" href="/f" linkLabel="Формула">
      Коротко
    </Hint>,
  );
  const pill = screen.getByRole('button', { name: 'Как считается' });
  expect(pill.getAttribute('aria-expanded')).toBe('false');
  await userEvent.click(pill);
  expect(pill.getAttribute('aria-expanded')).toBe('true');
  expect(screen.getByRole('link', { name: 'Формула' }).getAttribute('href')).toBe('/f');
  await userEvent.keyboard('{Escape}');
  expect(screen.queryByText('Коротко')).toBeNull();
  expect(window.localStorage.getItem('hint-test')).toBe('1');
});

it('закрывается кликом вне', async () => {
  render(
    <>
      <p>вне</p>
      <Hint label="Подсказка" storageKey="hint-test2">
        Текст
      </Hint>
    </>,
  );
  await userEvent.click(screen.getByRole('button', { name: 'Подсказка' }));
  await userEvent.click(screen.getByText('вне'));
  expect(screen.queryByText('Текст')).toBeNull();
});
