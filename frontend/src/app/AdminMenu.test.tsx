import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { RouterProvider, createMemoryRouter } from 'react-router-dom';
import { expect, it } from 'vitest';
import { API } from '../../tests/renderAs';
import { server } from '../../tests/server';
import { AuthProvider } from '@/shared/session';
import { ThemeProvider } from '@/shared/theme';
import { routes } from './router';

function openAdmin(path: string) {
  server.use(
    http.get(`${API}/api/auth/me`, () =>
      HttpResponse.json({
        id: 1,
        username: 'admin',
        role: 'admin',
        status: 'active',
        display_name: 'admin',
        athlete_id: null,
        captain_sports: [],
      }),
    ),
    http.get(`${API}/api/admin/access-requests/pending-count`, () => HttpResponse.json({ pending: 0 })),
  );
  const cache = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={cache}>
      <ThemeProvider>
        <AuthProvider>
          <RouterProvider router={createMemoryRouter(routes, { initialEntries: [path] })} />
        </AuthProvider>
      </ThemeProvider>
    </QueryClientProvider>,
  );
}

it('выпадающее «Админ» открывается по клику и закрывается по Esc с возвратом фокуса', async () => {
  openAdmin('/');
  const trigger = await screen.findByRole('button', { name: 'Админ' });
  expect(trigger.getAttribute('aria-expanded')).toBe('false');
  expect(screen.queryByRole('link', { name: 'Статус' })).toBeNull();
  await userEvent.click(trigger);
  expect(trigger.getAttribute('aria-expanded')).toBe('true');
  for (const name of ['Правки агента', 'Обновление данных', 'Управление', 'Статус']) {
    expect(screen.getByRole('link', { name })).toBeTruthy();
  }
  await userEvent.keyboard('{Escape}');
  expect(trigger.getAttribute('aria-expanded')).toBe('false');
  expect(document.activeElement).toBe(trigger);
});

it('закрывается по клику снаружи и после перехода по пункту', async () => {
  openAdmin('/');
  const trigger = await screen.findByRole('button', { name: 'Админ' });
  await userEvent.click(trigger);
  await userEvent.click(document.body);
  expect(trigger.getAttribute('aria-expanded')).toBe('false');
  await userEvent.click(trigger);
  await userEvent.click(screen.getByRole('link', { name: 'Статус' }));
  await waitFor(() => expect(trigger.getAttribute('aria-expanded')).toBe('false'));
});

it('«Админ» подсвечен, когда открыт раздел из выпадающего списка', async () => {
  openAdmin('/status');
  const trigger = await screen.findByRole('button', { name: 'Админ' });
  expect(trigger.getAttribute('aria-current')).toBe('true');
});

it('мобильное меню открывается как диалог, закрывается по Esc, «Меню» не активна без открытия', async () => {
  openAdmin('/status');
  const button = await screen.findByRole('button', { name: 'Меню' });
  expect(button.hasAttribute('data-open')).toBe(false);
  await userEvent.click(button);
  expect(screen.getByRole('dialog', { name: 'Меню' })).toBeTruthy();
  expect(button.hasAttribute('data-open')).toBe(true);
  await userEvent.keyboard('{Escape}');
  expect(screen.queryByRole('dialog')).toBeNull();
  expect(document.activeElement).toBe(button);
});

it('на /account/sessions ни один пункт нижней навигации не активен', async () => {
  openAdmin('/account/sessions');
  await screen.findByRole('button', { name: 'Админ' });
  const bottom = screen.getAllByRole('navigation', { name: 'Разделы' }).at(-1);
  expect(bottom?.querySelector('[aria-current]')).toBeNull();
});
