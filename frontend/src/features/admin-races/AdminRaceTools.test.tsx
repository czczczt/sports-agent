import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { expect, it } from 'vitest';
import { API, choose, renderAs } from '../../../tests/renderAs';
import { server } from '../../../tests/server';
import { AdminRaceTools } from './AdminRaceTools';

const raceDetail = {
  id: 5,
  competition_id: 1,
  name: '10 км',
  sport: 'trail',
  scoring_class: '10k',
  elevation_gain_m: 350,
  is_rl_series: false,
  special: 'regular',
};

async function openTools() {
  await userEvent.click(await screen.findByText('Управление дистанцией'));
}

it('капитан своего вида спорта правит параметры и грузит протокол, но не видит удаление', async () => {
  let patch: unknown = null;
  let upload: unknown = null;
  server.use(
    http.patch(`${API}/api/admin/races/5`, async ({ request }) => {
      patch = await request.json();
      return HttpResponse.json(raceDetail);
    }),
    http.post(`${API}/api/admin/races/5/manual-upload`, async ({ request }) => {
      upload = await request.json();
      return HttpResponse.json({ success: true, race_id: 5, imported_count: 1, message: 'Готово' });
    }),
  );
  renderAs('captain', <AdminRaceTools raceId={5} sport="trail" />, { sports: ['trail'] });
  await openTools();
  expect(screen.queryByRole('button', { name: 'Удалить протокол' })).toBeNull();

  const params = screen.getByRole('form', { name: 'Параметры дистанции' });
  await userEvent.type(within(params).getByLabelText('Набор высоты, м'), '350');
  await choose(within(params).getByRole('combobox', { name: 'Особый старт' }), 'Чемпионат мира');
  await userEvent.click(within(params).getByRole('button', { name: 'Сохранить параметры' }));
  await waitFor(() => expect(patch).not.toBeNull());
  expect(patch).toEqual({ elevation_gain_m: 350, special: 'worlds' });
  expect(await screen.findByText(/Сохранено:/)).toBeTruthy();

  const textarea = screen.getByLabelText('Строки протокола');
  await userEvent.click(textarea);
  await userEvent.paste('Иванов Иван;M;1990;Клуб;FIN;1;0:45:10');
  expect(
    within(screen.getByRole('table', { name: 'Предпросмотр протокола' })).getByText('45:10'),
  ).toBeTruthy();
  await userEvent.click(screen.getByRole('button', { name: /Загрузить/ }));
  await waitFor(() => expect(upload).not.toBeNull());
  expect(upload).toMatchObject({
    rows: [{ full_name_raw: 'Иванов Иван', chip_time_s: 2710, status: 'FIN' }],
  });
  expect(await screen.findByText(/Загружено строк: 1/)).toBeTruthy();
});

it('ошибки строк блокируют загрузку', async () => {
  renderAs('admin', <AdminRaceTools raceId={5} sport="run" />);
  await openTools();
  await userEvent.click(screen.getByLabelText('Строки протокола'));
  await userEvent.paste(';M;;;FIN;;0:50:00');
  expect((await screen.findByRole('alert')).textContent).toContain('Строка 1: не указано ФИО');
  expect((screen.getByRole('button', { name: /Загрузить/ }) as HTMLButtonElement).disabled).toBe(true);
});

it('капитан не видит инструменты чужого вида спорта', async () => {
  renderAs('captain', <AdminRaceTools raceId={5} sport="ski" />, { sports: ['trail'] });
  await screen.findByRole('presentation', {}, { timeout: 50 }).catch(() => null);
  expect(screen.queryByText('Управление дистанцией')).toBeNull();
});

it('обычный пользователь не видит инструменты', async () => {
  renderAs('user', <AdminRaceTools raceId={5} sport="run" />);
  await screen.findByRole('presentation', {}, { timeout: 50 }).catch(() => null);
  expect(screen.queryByText('Управление дистанцией')).toBeNull();
});

it('админ удаляет протокол после подтверждения', async () => {
  let deleted = 0;
  server.use(
    http.delete(`${API}/api/admin/races/5/protocol`, () => {
      deleted += 1;
      return HttpResponse.json({ success: true, race_id: 5, deleted_count: 12, message: 'Удалено' });
    }),
  );
  renderAs('admin', <AdminRaceTools raceId={5} sport="run" />);
  await openTools();
  await userEvent.click(screen.getByRole('button', { name: 'Удалить протокол' }));
  expect(deleted).toBe(0);
  await userEvent.click(screen.getByRole('button', { name: 'Подтвердить удаление' }));
  expect(await screen.findByText(/Удалено строк: 12/)).toBeTruthy();
  expect(deleted).toBe(1);
});
