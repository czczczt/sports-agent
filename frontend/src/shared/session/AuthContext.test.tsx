import { client } from '@/shared/api';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor } from '@testing-library/react';
import { http, HttpResponse } from 'msw';
import { expect, it } from 'vitest';
import { API } from '../../../tests/renderAs';
import { server } from '../../../tests/server';
import { AuthProvider, useAuth } from './AuthContext';

function Probe() {
  const { user, isLoading } = useAuth();
  return <p>{isLoading ? 'загрузка' : user ? `вошёл ${user.username}` : 'гость'}</p>;
}

function mount() {
  const cache = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={cache}>
      <AuthProvider>
        <Probe />
      </AuthProvider>
    </QueryClientProvider>,
  );
  return cache;
}

const me = { id: 1, username: 'u', role: 'user', display_name: 'U', captain_sports: [] };

it('401 на /me даёт «не авторизован» без ошибки', async () => {
  server.use(http.get(`${API}/api/auth/me`, () => HttpResponse.json({ detail: 'x' }, { status: 401 })));
  mount();
  expect(await screen.findByText('гость')).toBeTruthy();
});

it('401 любого запроса сбрасывает сессию один раз, параллельные запросы не зацикливают', async () => {
  let meCalls = 0;
  server.use(
    http.get(`${API}/api/auth/me`, () => {
      meCalls += 1;
      return HttpResponse.json(me);
    }),
    http.get(`${API}/api/status`, () => HttpResponse.json({ detail: 'expired' }, { status: 401 })),
  );
  mount();
  await screen.findByText('вошёл u');
  await Promise.allSettled([client.GET('/api/status'), client.GET('/api/status'), client.GET('/api/status')]);
  expect(await screen.findByText('гость')).toBeTruthy();
  await new Promise((resolve) => setTimeout(resolve, 50));
  expect(meCalls).toBe(1);
});

it('401 на логине не сбрасывает состояние и удаляется устаревший ключ', async () => {
  localStorage.setItem('auth_token', 'old');
  server.use(
    http.get(`${API}/api/auth/me`, () => HttpResponse.json(me)),
    http.post(`${API}/api/auth/login`, () =>
      HttpResponse.json({ detail: 'Неверный пароль' }, { status: 401 }),
    ),
  );
  mount();
  await screen.findByText('вошёл u');
  await expect(client.POST('/api/auth/login', { body: { username: 'a', password: 'b' } })).rejects.toThrow(
    'Неверный пароль',
  );
  await waitFor(() => expect(localStorage.getItem('auth_token')).toBeNull());
  expect(screen.getByText('вошёл u')).toBeTruthy();
});
