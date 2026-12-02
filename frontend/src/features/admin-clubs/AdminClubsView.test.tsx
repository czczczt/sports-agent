import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { expect, it } from 'vitest';
import { API, choose, renderAs } from '../../../tests/renderAs';
import { server } from '../../../tests/server';
import { AdminClubsView } from './AdminClubsView';

const patterns = [
  { id: 1, kind: 'include', match: 'substring', pattern: 'сбер', created_by: null, created_at: '2026-12-01' },
  { id: 2, kind: 'include', match: 'word', pattern: 'стт', created_by: null, created_at: '2026-12-01' },
  {
    id: 3,
    kind: 'exclude',
    match: 'substring',
    pattern: 'айсберг',
    created_by: null,
    created_at: '2026-12-01',
  },
];
const report = {
  matched: [
    { club: 'Сбербанк', rows: 12, athletes: 4 },
    { club: 'Сберегательный клуб', rows: 2, athletes: 0 },
  ],
  near_misses: [{ club: 'СБ Север', rows: 3, athletes: 1 }],
};
const idle = { job_status: null, finished_at: null, summary: null };

function mockApi(overrides: { rerun?: unknown } = {}) {
  server.use(
    http.get(`${API}/api/admin/club-patterns`, () => HttpResponse.json(patterns)),
    http.get(`${API}/api/admin/club-patterns/report`, () => HttpResponse.json(report)),
    http.get(`${API}/api/admin/club-patterns/rerun`, () => HttpResponse.json(overrides.rerun ?? idle)),
  );
}

it('показывает паттерны по группам и отчёт со счётчиками', async () => {
  mockApi();
  renderAs('admin', <AdminClubsView />);
  const include = await screen.findByRole('region', { name: 'Клуб Сбера' });
  expect(within(include).getByText(/сбер · подстрока/)).toBeTruthy();
  expect(within(include).getByText(/стт · целое слово/)).toBeTruthy();
  expect(within(screen.getByRole('region', { name: 'Стоп-лист' })).getByText(/айсберг/)).toBeTruthy();
  const table = await screen.findByRole('table', { name: 'Сработавшие клубы' });
  const row = within(table).getByText('Сбербанк').closest('tr') as HTMLElement;
  expect(within(row).getByText('12')).toBeTruthy();
  expect(within(row).getByText('4')).toBeTruthy();
  expect(screen.getByText('Возможные пропуски (1)')).toBeTruthy();
});

it('добавляет в стоп-лист одним кликом из отчёта', async () => {
  mockApi();
  let body: unknown = null;
  server.use(
    http.post(`${API}/api/admin/club-patterns`, async ({ request }) => {
      body = await request.json();
      return HttpResponse.json({ ...patterns[2], id: 9 }, { status: 201 });
    }),
  );
  renderAs('admin', <AdminClubsView />);
  await userEvent.click(await screen.findByRole('button', { name: 'В стоп-лист: Сберегательный клуб' }));
  await waitFor(() => expect(body).not.toBeNull());
  expect(body).toEqual({ kind: 'exclude', match: 'substring', pattern: 'Сберегательный клуб' });
});

it('добавляет и удаляет паттерн, показывает ошибку дубля', async () => {
  mockApi();
  let added: unknown = null;
  let removed: string | null = null;
  server.use(
    http.post(`${API}/api/admin/club-patterns`, async ({ request }) => {
      added = await request.json();
      return HttpResponse.json({ detail: 'Такой паттерн уже есть' }, { status: 409 });
    }),
    http.delete(`${API}/api/admin/club-patterns/:id`, ({ params }) => {
      removed = String(params.id);
      return new HttpResponse(null, { status: 204 });
    }),
  );
  renderAs('admin', <AdminClubsView />);
  const form = await screen.findByRole('form', { name: 'Новый паттерн' });
  await choose(within(form).getByRole('combobox', { name: 'Тип' }), 'Стоп');
  await choose(within(form).getByRole('combobox', { name: 'Совпадение' }), 'Целое');
  await userEvent.type(within(form).getByLabelText('Паттерн'), 'Лёд');
  await userEvent.click(within(form).getByRole('button', { name: 'Добавить' }));
  expect((await screen.findAllByRole('alert'))[0]?.textContent).toContain('Такой паттерн уже есть');
  expect(added).toEqual({ kind: 'exclude', match: 'word', pattern: 'Лёд' });
  await userEvent.click(screen.getByRole('button', { name: 'Удалить паттерн стт' }));
  await waitFor(() => expect(removed).toBe('2'));
});

it('перезапуск детектора: запрос, статус и итог прошлого прогона', async () => {
  mockApi({
    rerun: {
      job_status: 'succeeded',
      finished_at: '2026-12-01T10:00:00',
      summary: { rows_linked: 5, athletes_flagged: 2, clubs_updated: 1 },
    },
  });
  let posted = false;
  server.use(
    http.post(`${API}/api/admin/club-patterns/rerun`, () => {
      posted = true;
      return HttpResponse.json({ job_status: 'todo' }, { status: 202 });
    }),
  );
  renderAs('admin', <AdminClubsView />);
  expect(await screen.findByText('Завершён')).toBeTruthy();
  expect(screen.getByText(/привязано строк — 5, спортсменов на проверку — 2/)).toBeTruthy();
  await userEvent.click(screen.getByRole('button', { name: 'Перезапустить детектор' }));
  await waitFor(() => expect(posted).toBe(true));
});

it('кнопка перезапуска заблокирована, пока задача в очереди', async () => {
  mockApi({ rerun: { job_status: 'doing', finished_at: null, summary: null } });
  renderAs('admin', <AdminClubsView />);
  expect(await screen.findByText('Выполняется')).toBeTruthy();
  expect((screen.getByRole('button', { name: 'Перезапустить детектор' }) as HTMLButtonElement).disabled).toBe(
    true,
  );
});

it('ошибка отчёта и пустой отчёт', async () => {
  server.use(
    http.get(`${API}/api/admin/club-patterns`, () => HttpResponse.json([])),
    http.get(`${API}/api/admin/club-patterns/report`, () =>
      HttpResponse.json({ detail: 'БД недоступна' }, { status: 500 }),
    ),
    http.get(`${API}/api/admin/club-patterns/rerun`, () => HttpResponse.json(idle)),
  );
  renderAs('admin', <AdminClubsView />);
  expect(await screen.findByText('Паттернов нет')).toBeTruthy();
  expect(await screen.findByText('БД недоступна')).toBeTruthy();
});

it('капитан не видит страницу', async () => {
  renderAs('captain', <AdminClubsView />);
  expect(await screen.findByText('Требуются права администратора')).toBeTruthy();
});
