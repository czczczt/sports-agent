import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { expect, it } from 'vitest';
import { API, choose, renderAs } from '../../../tests/renderAs';
import { server } from '../../../tests/server';
import { AdminSettingsView } from './AdminSettingsView';

it('сохраняет числовую настройку числом, строковую строкой', async () => {
  const patches: unknown[] = [];
  server.use(
    http.get(`${API}/api/admin/settings`, () =>
      HttpResponse.json([
        { key: 'top_n_verify', value: 10, value_type: 'integer', minimum: 1, maximum: 100 },
        {
          key: 'rating_period',
          value: 'rolling',
          value_type: 'string',
          choices: ['rolling', 'calendar_year', 'ski_season'],
        },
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

  await choose(screen.getByRole('combobox', { name: 'Период рейтинга' }), 'Календарный год');
  await userEvent.click(forms[1]?.querySelector('button[type="submit"]') as HTMLElement);
  await waitFor(() => expect(patches).toHaveLength(2));
  expect(patches[1]).toEqual({ key: 'rating_period', value: 'calendar_year' });
});

it('пустое числовое значение блокирует сохранение', async () => {
  server.use(
    http.get(`${API}/api/admin/settings`, () =>
      HttpResponse.json([
        { key: 'raw_ttl_days', value: 30, value_type: 'integer', minimum: 1, maximum: 365 },
      ]),
    ),
  );
  renderAs('admin', <AdminSettingsView />);
  await userEvent.clear(await screen.findByLabelText('Хранение сырых данных, дней'));
  expect((screen.getByRole('button', { name: 'Сохранить' }) as HTMLButtonElement).disabled).toBe(true);
});

it('капитан не видит настройки', async () => {
  renderAs('captain', <AdminSettingsView />);
  expect(await screen.findByText('Требуются права администратора')).toBeTruthy();
});

it('числовой диапазон проверяется на клиенте', async () => {
  server.use(
    http.get(`${API}/api/admin/settings`, () =>
      HttpResponse.json([
        { key: 'top_n_verify', value: 10, value_type: 'integer', minimum: 1, maximum: 100 },
      ]),
    ),
  );
  renderAs('admin', <AdminSettingsView />);
  const input = await screen.findByLabelText('Размер топа для проверки сотрудников');
  expect(input.getAttribute('min')).toBe('1');
  expect(input.getAttribute('max')).toBe('100');
  await userEvent.clear(input);
  await userEvent.type(input, '500');
  expect(screen.getByText('Значение не больше 100')).toBeTruthy();
  expect((screen.getByRole('button', { name: 'Сохранить' }) as HTMLButtonElement).disabled).toBe(true);
});

it('легаси-настройка без метаданных только для чтения, ответ 422 показывается у поля', async () => {
  server.use(
    http.get(`${API}/api/admin/settings`, () =>
      HttpResponse.json([
        { key: 'legacy_flag', value: 'x', value_type: null },
        { key: 'match_threshold', value: 0.8, value_type: 'number', minimum: 0, maximum: 1 },
      ]),
    ),
    http.patch(`${API}/api/admin/settings`, () =>
      HttpResponse.json({ detail: [{ loc: ['body', 'value'], msg: 'вне диапазона' }] }, { status: 422 }),
    ),
  );
  renderAs('admin', <AdminSettingsView />);
  expect(await screen.findByText('Только для чтения')).toBeTruthy();
  expect(screen.getAllByRole('button', { name: 'Сохранить' })).toHaveLength(1);
  await userEvent.click(screen.getByRole('button', { name: 'Сохранить' }));
  expect((await screen.findByRole('alert')).textContent).toContain('вне диапазона');
});
