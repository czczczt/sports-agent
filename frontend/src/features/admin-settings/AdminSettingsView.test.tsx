import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { expect, it } from 'vitest';
import { API, renderAs } from '../../../tests/renderAs';
import { server } from '../../../tests/server';
import { AdminSettingsView } from './AdminSettingsView';

it('сохраняет числовую настройку числом, строковую строкой', async () => {
  const patches: unknown[] = [];
  server.use(
    http.get(`${API}/api/admin/settings`, () =>
      HttpResponse.json([
        { key: 'top_n_verify', value: 10 },
        { key: 'rating_period', value: 'rolling' },
      ]),
    ),
    http.patch(`${API}/api/admin/settings`, async ({ request }) => {
      const body = (await request.json()) as { key: string; value: unknown };
      patches.push(body);
      return HttpResponse.json(body);
    }),
  );
  renderAs('admin', <AdminSettingsView />);
  const top = await screen.findByLabelText('Размер топа для проверки сотрудников');
  await userEvent.clear(top);
  await userEvent.type(top, '25');
  const forms = screen.getAllByRole('form');
  await userEvent.click(forms[0]?.querySelector('button') as HTMLElement);
  await waitFor(() => expect(patches).toHaveLength(1));
  expect(patches[0]).toEqual({ key: 'top_n_verify', value: 25 });

  const period = screen.getByLabelText('Период рейтинга');
  await userEvent.clear(period);
  await userEvent.type(period, 'calendar_year');
  await userEvent.click(forms[1]?.querySelector('button') as HTMLElement);
  await waitFor(() => expect(patches).toHaveLength(2));
  expect(patches[1]).toEqual({ key: 'rating_period', value: 'calendar_year' });
});

it('пустое числовое значение блокирует сохранение', async () => {
  server.use(
    http.get(`${API}/api/admin/settings`, () => HttpResponse.json([{ key: 'raw_ttl_days', value: 30 }])),
  );
  renderAs('admin', <AdminSettingsView />);
  await userEvent.clear(await screen.findByLabelText('Хранение сырых данных, дней'));
  expect((screen.getByRole('button', { name: 'Сохранить' }) as HTMLButtonElement).disabled).toBe(true);
});

it('капитан не видит настройки', async () => {
  renderAs('captain', <AdminSettingsView />);
  expect(await screen.findByText('Требуются права администратора')).toBeTruthy();
});
