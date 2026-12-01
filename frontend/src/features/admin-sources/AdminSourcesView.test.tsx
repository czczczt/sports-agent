import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { expect, it } from 'vitest';
import { API, renderAs } from '../../../tests/renderAs';
import { server } from '../../../tests/server';
import { AdminSourcesView } from './AdminSourcesView';

const source = {
  id: 3,
  name: 'RussiaRunning',
  platform: 'russiarunning',
  base_url: 'https://russiarunning.com',
  enabled: true,
  priority: 100,
  sport_types: 'run,trail',
};

it('обновляет приоритет и включение источника', async () => {
  let patch: unknown = null;
  server.use(
    http.get(`${API}/api/admin/sources`, () => HttpResponse.json([source])),
    http.patch(`${API}/api/admin/sources/3`, async ({ request }) => {
      patch = await request.json();
      return HttpResponse.json({ ...source, priority: 50, enabled: false });
    }),
  );
  renderAs('admin', <AdminSourcesView />);
  const form = await screen.findByRole('form', { name: 'Источник RussiaRunning' });
  const priority = screen.getByLabelText('Приоритет');
  await userEvent.clear(priority);
  await userEvent.type(priority, '50');
  await userEvent.click(screen.getByLabelText('Источник включён'));
  await userEvent.click(screen.getByRole('button', { name: 'Сохранить' }));
  await waitFor(() => expect(patch).not.toBeNull());
  expect(patch).toEqual({
    enabled: false,
    priority: 50,
    base_url: 'https://russiarunning.com',
    sport_types: 'run,trail',
  });
  expect(form).toBeTruthy();
  expect(await screen.findByText('Изменения сохранены')).toBeTruthy();
});

it('капитан не видит источники', async () => {
  renderAs('captain', <AdminSourcesView />);
  expect(await screen.findByText('Требуются права администратора')).toBeTruthy();
});
