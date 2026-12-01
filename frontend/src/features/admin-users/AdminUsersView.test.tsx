import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { expect, it } from 'vitest';
import { API, choose, renderAs } from '../../../tests/renderAs';
import { server } from '../../../tests/server';
import { AdminUsersView } from './AdminUsersView';

const user = {
  id: 7,
  username: 'petrov',
  email: 'p@example.com',
  role: 'user',
  status: 'active',
  display_name: 'Петров',
  athlete_id: null,
  captain_sports: [],
  created_at: '2026-10-01T00:00:00Z',
};

it('фильтрует по роли через URL и редактирует пользователя', async () => {
  const seen: string[] = [];
  let patch: unknown = null;
  server.use(
    http.get(`${API}/api/admin/users`, ({ request }) => {
      seen.push(new URL(request.url).search);
      return HttpResponse.json([user]);
    }),
    http.patch(`${API}/api/admin/users/7`, async ({ request }) => {
      patch = await request.json();
      return HttpResponse.json({ ...user, role: 'captain', captain_sports: ['run'] });
    }),
  );
  renderAs('admin', <AdminUsersView />, { route: '/admin/users?role=captain' });
  await screen.findByText('petrov');
  expect(seen[0]).toContain('role=captain');

  await userEvent.click(screen.getByRole('button', { name: 'Изменить petrov' }));
  const form = await screen.findByRole('form', { name: 'Пользователь petrov' });
  await choose(within(form).getByRole('combobox', { name: 'Роль' }), 'Капитан');
  await userEvent.click(await screen.findByLabelText('Бег'));
  await userEvent.click(screen.getByRole('button', { name: 'Сохранить' }));

  await waitFor(() => expect(patch).not.toBeNull());
  expect(patch).toMatchObject({ role: 'captain', status: 'active', captain_sports: ['run'] });
  expect(await screen.findByText('Изменения сохранены')).toBeTruthy();
});

it('показывает ошибку API при сохранении', async () => {
  server.use(
    http.get(`${API}/api/admin/users`, () => HttpResponse.json([user])),
    http.patch(`${API}/api/admin/users/7`, () =>
      HttpResponse.json({ detail: 'Нельзя изменить себя' }, { status: 409 }),
    ),
  );
  renderAs('admin', <AdminUsersView />);
  await userEvent.click(await screen.findByRole('button', { name: 'Изменить petrov' }));
  await userEvent.click(await screen.findByRole('button', { name: 'Сохранить' }));
  expect((await screen.findByRole('alert')).textContent).toContain('Нельзя изменить себя');
});

it('капитан и пользователь не видят раздел', async () => {
  renderAs('captain', <AdminUsersView />);
  expect(await screen.findByText('Требуются права администратора')).toBeTruthy();
});

const list = [user, { ...user, id: 8, username: 'blocked1', status: 'blocked', city: 'Казань' }];

it('блокировка требует подтверждения и отправляет только статус', async () => {
  let patch: unknown = null;
  server.use(
    http.get(`${API}/api/admin/users`, () => HttpResponse.json(list)),
    http.patch(`${API}/api/admin/users/7`, async ({ request }) => {
      patch = await request.json();
      return HttpResponse.json({ ...user, status: 'blocked' });
    }),
  );
  renderAs('admin', <AdminUsersView />);
  await userEvent.click(await screen.findByRole('button', { name: 'Заблокировать petrov' }));
  expect(screen.getByText('Все сессии пользователя будут завершены')).toBeTruthy();
  expect(patch).toBeNull();
  await userEvent.click(screen.getByRole('button', { name: 'Подтвердить petrov' }));
  await waitFor(() => expect(patch).toEqual({ status: 'blocked' }));
  expect(screen.getByRole('button', { name: 'Разблокировать blocked1' })).toBeTruthy();
  expect(screen.getByText('Казань')).toBeTruthy();
});

async function openCreate() {
  await userEvent.click(await screen.findByRole('button', { name: 'Создать пользователя' }));
  return screen.findByRole('form', { name: 'Новый пользователь' });
}

it('создаёт пользователя: captain_sports отправляются только для капитана', async () => {
  const bodies: unknown[] = [];
  server.use(
    http.get(`${API}/api/admin/users`, () => HttpResponse.json([])),
    http.post(`${API}/api/admin/users`, async ({ request }) => {
      bodies.push(await request.json());
      return HttpResponse.json({ ...user, id: 9 });
    }),
  );
  renderAs('admin', <AdminUsersView />);
  const form = await openCreate();
  expect(within(form).queryByLabelText('Бег')).toBeNull();
  await userEvent.type(within(form).getByLabelText('Логин'), 'newbie');
  await userEvent.type(within(form).getByLabelText('Пароль'), 'long-enough-pass');
  await userEvent.click(within(form).getByRole('button', { name: 'Создать' }));
  await waitFor(() => expect(bodies).toHaveLength(1));
  expect(bodies[0]).toMatchObject({
    username: 'newbie',
    role: 'user',
    status: 'active',
    captain_sports: [],
    email: null,
  });
  expect(await screen.findByText('Пользователь newbie создан')).toBeTruthy();
  expect((within(form).getByLabelText('Пароль') as HTMLInputElement).value).toBe('');

  await choose(within(form).getByRole('combobox', { name: 'Роль' }), 'Капитан');
  await userEvent.click(await within(form).findByLabelText('Биатлон'));
  await userEvent.type(within(form).getByLabelText('Логин'), 'cap');
  await userEvent.type(within(form).getByLabelText('Пароль'), 'long-enough-pass');
  await userEvent.click(within(form).getByRole('button', { name: 'Создать' }));
  await waitFor(() => expect(bodies).toHaveLength(2));
  expect(bodies[1]).toMatchObject({ role: 'captain', captain_sports: ['biathlon'] });
});

it('валидирует пароль на клиенте и не отправляет запрос', async () => {
  let posts = 0;
  server.use(
    http.get(`${API}/api/admin/users`, () => HttpResponse.json([])),
    http.post(`${API}/api/admin/users`, () => {
      posts += 1;
      return HttpResponse.json(user);
    }),
  );
  renderAs('admin', <AdminUsersView />);
  const form = await openCreate();
  await userEvent.type(within(form).getByLabelText('Логин'), 'newbie');
  await userEvent.type(within(form).getByLabelText('Пароль'), 'short');
  await userEvent.click(within(form).getByRole('button', { name: 'Создать' }));
  expect((await within(form).findByRole('alert')).textContent).toContain('от 10 до 128');
  expect(posts).toBe(0);
});

it('показывает 409 и 422 при создании', async () => {
  let status = 409;
  server.use(
    http.get(`${API}/api/admin/users`, () => HttpResponse.json([])),
    http.post(`${API}/api/admin/users`, () =>
      status === 409
        ? HttpResponse.json({ detail: 'exists' }, { status: 409 })
        : HttpResponse.json({ detail: [{ loc: ['body', 'email'], msg: 'bad email' }] }, { status: 422 }),
    ),
  );
  renderAs('admin', <AdminUsersView />);
  const form = await openCreate();
  await userEvent.type(within(form).getByLabelText('Логин'), 'newbie');
  await userEvent.type(within(form).getByLabelText('Пароль'), 'long-enough-pass');
  await userEvent.click(within(form).getByRole('button', { name: 'Создать' }));
  expect((await within(form).findByRole('alert')).textContent).toContain('уже существует');
  status = 422;
  await userEvent.click(within(form).getByRole('button', { name: 'Создать' }));
  await waitFor(() => expect(within(form).getByRole('alert').textContent).toContain('bad email'));
});
