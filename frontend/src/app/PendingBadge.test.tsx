import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { RouterProvider, createMemoryRouter } from 'react-router-dom';
import { expect, it, vi } from 'vitest';
import { API, type Role } from '../../tests/renderAs';
import { server } from '../../tests/server';
import { AuthProvider } from '@/shared/session';
import { ThemeProvider } from '@/shared/theme';
import { routes } from './router';

const COUNT_URL = `${API}/api/admin/access-requests/pending-count`;

function open(role: Role, count: () => Response | Promise<Response>) {
  const hit = vi.fn(count);
  server.use(
    http.get(`${API}/api/auth/me`, () =>
      HttpResponse.json({
        id: 1,
        username: role,
        role,
        status: 'active',
        display_name: role,
        athlete_id: null,
        captain_sports: role === 'captain' ? ['run'] : [],
      }),
    ),
    http.get(COUNT_URL, () => hit()),
  );
  const cache = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={cache}>
      <ThemeProvider>
        <AuthProvider>
          <RouterProvider router={createMemoryRouter(routes, { initialEntries: ['/'] })} />
        </AuthProvider>
      </ThemeProvider>
    </QueryClientProvider>,
  );
  return hit;
}

const pending = (n: number) => () => HttpResponse.json({ pending: n });

it('админ видит бейдж с числом заявок на «Админ» и в «Управление» мобильного меню', async () => {
  open('admin', pending(3));
  const [badge] = await screen.findAllByRole('img', { name: 'Заявок на рассмотрении: 3' });
  expect(badge?.textContent).toBe('3');
  expect(badge?.closest('button')?.textContent).toContain('Админ');
  await userEvent.click(screen.getByRole('button', { name: 'Меню' }));
  const inSheet = screen.getByRole('link', { name: /Управление/ });
  expect(inSheet.querySelector('.nav-badge')?.textContent).toBe('3');
});

it('капитан видит бейдж с числом заявок в «Управление», в том числе в мобильном меню', async () => {
  open('captain', pending(3));
  const [badge] = await screen.findAllByRole('img', { name: 'Заявок на рассмотрении: 3' });
  expect(badge?.closest('a')?.textContent).toContain('Управление');
  await userEvent.click(screen.getByRole('button', { name: 'Меню' }));
  expect(screen.getAllByRole('img', { name: 'Заявок на рассмотрении: 3' }).length).toBe(2);
});

it.each<Role>(['admin', 'captain'])('%s: при нуле бейдж скрыт', async (role) => {
  const hit = open(role, pending(0));
  await screen.findAllByRole('link', { name: 'Рейтинг' });
  await vi.waitFor(() => expect(hit).toHaveBeenCalled());
  expect(screen.queryByRole('img', { name: /Заявок на рассмотрении/ })).toBeNull();
});

it('обычному пользователю бейдж не показывается и запрос не уходит', async () => {
  const hit = open('user', pending(5));
  await screen.findAllByRole('link', { name: 'Рейтинг' });
  expect(screen.queryByRole('img', { name: /Заявок на рассмотрении/ })).toBeNull();
  expect(hit).not.toHaveBeenCalled();
});

it('ошибка запроса скрывает бейдж без сообщения об ошибке', async () => {
  const hit = open('admin', () => HttpResponse.json({ detail: 'boom' }, { status: 500 }));
  await screen.findByRole('button', { name: 'Админ' });
  await vi.waitFor(() => expect(hit).toHaveBeenCalled());
  expect(screen.queryByRole('img', { name: /Заявок на рассмотрении/ })).toBeNull();
  expect(screen.queryByRole('alert')).toBeNull();
});
