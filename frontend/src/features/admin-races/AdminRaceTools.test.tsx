import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { expect, it } from 'vitest';
import { API, choose, mockLayout, renderAs } from '../../../tests/renderAs';
import { server } from '../../../tests/server';
import { AdminRaceTools, RaceToolsHint } from './AdminRaceTools';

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
  await screen.findByRole('heading', { name: 'Управление дистанцией' });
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

async function paramsForm(sport: string, sports?: string[]) {
  renderAs('admin', <AdminRaceTools raceId={5} sport={sport} />, { sports });
  await openTools();
  return screen.getByRole('form', { name: 'Параметры дистанции' });
}

const comboLabels = async (combo: HTMLElement) => {
  mockLayout();
  combo.focus();
  await userEvent.keyboard('{ArrowDown}');
  return screen.getAllByRole('option').map((o) => o.textContent);
};

it('классы дистанции зависят от вида спорта', async () => {
  const form = await paramsForm('run');
  const labels = await comboLabels(within(form).getByRole('combobox', { name: 'Класс зачёта' }));
  expect(labels).toContain('Полумарафон');
  expect(labels).toContain('1 миля');
  expect(labels).not.toContain('Спринт');
  expect(labels?.slice(0, 2)).toEqual(['Не менять', 'Не задан (снять)']);
});

it('для трейла классов нет, «снять» отправляет null, «не менять» не отправляет поле', async () => {
  const bodies: unknown[] = [];
  server.use(
    http.patch(`${API}/api/admin/races/5`, async ({ request }) => {
      bodies.push(await request.json());
      return HttpResponse.json(raceDetail);
    }),
  );
  const form = await paramsForm('trail');
  const combo = within(form).getByRole('combobox', { name: 'Класс зачёта' });
  expect(await comboLabels(combo)).toEqual(['Не менять', 'Не задан (снять)']);
  await userEvent.keyboard('{Escape}');
  await userEvent.click(within(form).getByRole('button', { name: 'Сохранить параметры' }));
  await waitFor(() => expect(bodies).toHaveLength(1));
  expect(bodies[0]).toEqual({});
  await choose(combo, 'Не задан');
  await userEvent.click(within(form).getByRole('button', { name: 'Сохранить параметры' }));
  await waitFor(() => expect(bodies).toHaveLength(2));
  expect(bodies[1]).toEqual({ scoring_class: null });
});

it('при смене спорта несовместимый класс сбрасывается', async () => {
  const bodies: unknown[] = [];
  server.use(
    http.patch(`${API}/api/admin/races/5`, async ({ request }) => {
      bodies.push(await request.json());
      return HttpResponse.json(raceDetail);
    }),
  );
  const form = await paramsForm('run');
  await choose(within(form).getByRole('combobox', { name: 'Класс зачёта' }), 'Марафон');
  await choose(within(form).getByRole('combobox', { name: 'Вид спорта' }), 'Триатлон');
  await userEvent.click(within(form).getByRole('button', { name: 'Сохранить параметры' }));
  await waitFor(() => expect(bodies).toHaveLength(1));
  expect(bodies[0]).toEqual({ sport: 'triathlon' });
});

it('секция управления раскрыта сразу, подсказка в шапке ведёт на неё', async () => {
  renderAs(
    'admin',
    <>
      <RaceToolsHint sport="run" />
      <AdminRaceTools raceId={5} sport="run" />
    </>,
  );
  const section = await screen.findByRole('region', { name: 'Управление дистанцией' });
  expect(section.id).toBe('race-tools');
  expect(section.closest('details')).toBeNull();
  expect(screen.getByRole('link', { name: 'Инструменты ниже' }).getAttribute('href')).toBe('#race-tools');
});

it('подсказка скрыта у пользователя без прав', async () => {
  renderAs('user', <RaceToolsHint sport="run" />);
  await screen.findByRole('presentation', {}, { timeout: 50 }).catch(() => null);
  expect(screen.queryByRole('link', { name: 'Инструменты ниже' })).toBeNull();
});
