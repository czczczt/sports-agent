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
