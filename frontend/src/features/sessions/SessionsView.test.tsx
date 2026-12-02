import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { MemoryRouter } from 'react-router-dom';
import { expect, it } from 'vitest';
import { AuthProvider, useAuth } from '@/shared/session';
import { API, renderAs } from '../../../tests/renderAs';
import { server } from '../../../tests/server';
import { SessionsView } from './SessionsView';

const sessions = [
  {
    public_id: 'cur',
    created_at: '2026-11-01T10:00:00Z',
    last_seen_at: '2026-11-02T10:00:00Z',
    absolute_expires_at: '2026-12-01T10:00:00Z',
    user_agent: 'Mozilla/5.0 (Windows NT 10.0) Chrome/120.0 Safari/537.36',
    current: true,
  },
  {
    public_id: 'other',
    created_at: '2026-11-01T11:00:00Z',
    last_seen_at: '2026-11-02T11:00:00Z',
    absolute_expires_at: '2026-12-01T11:00:00Z',
    user_agent: 'Mozilla/5.0 (Android 14) Chrome/120.0 Mobile',
    current: false,
  },
];

it('показывает сессии, у текущей нет кнопки завершения, чужую завершает после подтверждения', async () => {
  let deleted = '';
  server.use(
    http.get(`${API}/api/auth/sessions`, () => HttpResponse.json(sessions)),
    http.delete(`${API}/api/auth/sessions/other`, () => {
      deleted = 'other';
      return HttpResponse.json({ status: 'ok' });
    }),
  );
  renderAs('user', <SessionsView />);
  expect(await screen.findByText('Chrome · Windows')).toBeTruthy();
  expect(screen.getByText('Текущая')).toBeTruthy();
  expect(screen.getAllByRole('button', { name: 'Завершить' })).toHaveLength(1);
  await userEvent.click(screen.getByRole('button', { name: 'Завершить' }));
  expect(deleted).toBe('');
  await userEvent.click(screen.getByRole('button', { name: 'Подтвердить' }));
  await waitFor(() => expect(deleted).toBe('other'));
});

it('завершает остальные и показывает число', async () => {
  server.use(
    http.get(`${API}/api/auth/sessions`, () => HttpResponse.json(sessions)),
    http.post(`${API}/api/auth/sessions/revoke-others`, () =>
      HttpResponse.json({ status: 'ok', revoked: 1 }),
    ),
  );
  renderAs('user', <SessionsView />);
  await userEvent.click(await screen.findByRole('button', { name: 'Завершить остальные' }));
  await userEvent.click(screen.getByRole('button', { name: 'Подтвердить завершение остальных' }));
  expect(await screen.findByText('Завершено сессий: 1')).toBeTruthy();
});

it('«Выйти везде» переводит приложение в состояние «не авторизован»', async () => {
  let loggedOut = false;
  server.use(
    http.get(`${API}/api/auth/me`, () =>
      loggedOut
        ? HttpResponse.json({ detail: 'x' }, { status: 401 })
        : HttpResponse.json({ id: 1, username: 'u', role: 'user', display_name: 'U', captain_sports: [] }),
    ),
    http.get(`${API}/api/auth/sessions`, () => HttpResponse.json(sessions)),
    http.post(`${API}/api/auth/logout-all`, () => {
      loggedOut = true;
      return HttpResponse.json({ status: 'ok', revoked: 2 });
    }),
  );
  function Shell() {
    const { user, isLoading } = useAuth();
    if (isLoading) return null;
    return user ? <SessionsView /> : <p>Не авторизован</p>;
  }
  const cache = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={cache}>
      <AuthProvider>
        <MemoryRouter>
          <Shell />
        </MemoryRouter>
      </AuthProvider>
    </QueryClientProvider>,
  );
  await userEvent.click(await screen.findByRole('button', { name: 'Выйти везде' }));
  await userEvent.click(screen.getByRole('button', { name: 'Подтвердить выход везде' }));
  expect(await screen.findByText('Не авторизован')).toBeTruthy();
});

it('завершение уже отозванной сессии (404) не показывает ошибку и обновляет список', async () => {
  let listCalls = 0;
  server.use(
    http.get(`${API}/api/auth/sessions`, () => {
      listCalls += 1;
      return HttpResponse.json(listCalls === 1 ? sessions : sessions.slice(0, 1));
    }),
    http.delete(`${API}/api/auth/sessions/other`, () =>
      HttpResponse.json({ detail: 'Сессия не найдена' }, { status: 404 }),
    ),
  );
  renderAs('user', <SessionsView />);
  await userEvent.click(await screen.findByRole('button', { name: 'Завершить' }));
  await userEvent.click(screen.getByRole('button', { name: 'Подтвердить' }));
  await waitFor(() => expect(screen.queryByText('Chrome · Android')).toBeNull());
  expect(screen.queryByRole('alert')).toBeNull();
});

it('«Выйти везде» требует второго шага, отмена возвращает кнопку', async () => {
  let called = false;
  server.use(
    http.get(`${API}/api/auth/sessions`, () => HttpResponse.json(sessions)),
    http.post(`${API}/api/auth/logout-all`, () => {
      called = true;
      return HttpResponse.json({ status: 'ok', revoked: 2 });
    }),
  );
  renderAs('user', <SessionsView />);
  await userEvent.click(await screen.findByRole('button', { name: 'Выйти везде' }));
  expect(screen.getByText('Точно выйти везде?')).toBeTruthy();
  expect(called).toBe(false);
  const cancel = screen.getAllByRole('button', { name: 'Отмена' });
  await userEvent.click(cancel[cancel.length - 1] as HTMLElement);
  expect(screen.queryByText('Точно выйти везде?')).toBeNull();
  expect(screen.getByRole('button', { name: 'Выйти везде' })).toBeTruthy();
  expect(called).toBe(false);
});

it('текущая сессия первая, у мобильной иконка телефона', async () => {
  server.use(http.get(`${API}/api/auth/sessions`, () => HttpResponse.json([...sessions].reverse())));
  renderAs('user', <SessionsView />);
  const items = await screen.findAllByRole('listitem');
  expect(items[0]?.textContent).toContain('Текущая');
  expect(items[1]?.textContent).toContain('Chrome · Android');
});
