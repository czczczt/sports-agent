import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { RouterProvider, createMemoryRouter } from 'react-router-dom';
import { expect, it } from 'vitest';
import { API, type Role } from '../../tests/renderAs';
import { server } from '../../tests/server';
import { AuthProvider } from '@/shared/session';
import { ThemeProvider } from '@/shared/theme';
import { routes } from './router';

function open(role: Role, path: string, sports: string[] = []) {
  server.use(
    http.get(`${API}/api/auth/me`, () =>
      HttpResponse.json({
        id: 1,
        username: role,
        role,
        status: 'active',
        display_name: role,
        athlete_id: null,
        captain_sports: sports,
      }),
    ),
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

it('пользователь не видит пункт «Управление», прямой URL показывает отказ', async () => {
  open('user', '/admin/users');
  expect(await screen.findByText('Требуются права администратора')).toBeTruthy();
  expect(screen.queryByRole('link', { name: 'Управление' })).toBeNull();
  expect(screen.queryByRole('link', { name: 'Пользователи' })).toBeNull();
});

it('капитан видит только раздел «Спортсмены» и отказ на админских страницах', async () => {
  open('captain', '/admin/sources', ['run']);
  expect(await screen.findByText('Требуются права администратора')).toBeTruthy();
  expect(screen.getAllByRole('link', { name: 'Управление' })[0]?.getAttribute('href')).toBe(
    '/admin/athletes',
  );
  expect(screen.getByRole('link', { name: 'Спортсмены' })).toBeTruthy();
  expect(screen.queryByRole('link', { name: 'Пользователи' })).toBeNull();
  expect(screen.queryByRole('link', { name: 'Источники' })).toBeNull();
  expect(screen.queryByRole('link', { name: 'Клубы Сбера' })).toBeNull();
  expect(screen.queryByRole('link', { name: 'Сводка' })).toBeNull();
  expect(screen.queryByRole('link', { name: 'Настройки' })).toBeNull();
});

it('админ видит все подразделы управления', async () => {
  open('admin', '/admin/settings');
  server.use(http.get(`${API}/api/admin/settings`, () => HttpResponse.json([])));
  for (const name of ['Сводка', 'Спортсмены', 'Пользователи', 'Источники', 'Клубы Сбера', 'Настройки']) {
    expect(await screen.findByRole('link', { name })).toBeTruthy();
  }
  await userEvent.click(screen.getByRole('button', { name: 'Админ' }));
  expect(screen.getByRole('link', { name: 'Управление' }).getAttribute('href')).toBe('/admin/summary');
});
