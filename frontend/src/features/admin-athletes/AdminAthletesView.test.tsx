import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { expect, it, vi } from 'vitest';
import { API, choose, renderAs } from '../../../tests/renderAs';
import { server } from '../../../tests/server';
import { AdminAthletesView } from './AdminAthletesView';

const athlete = {
  id: 11,
  display_name: 'Иванов Иван',
  first_name: 'Иван',
  last_name: 'Иванов',
  middle_name: null,
  birth_date: '1990-05-01',
  birth_year: 1990,
  gender: 'M',
  city: 'Москва',
  club: 'Клуб',
  employee_status: 'presumed',
  employee_since: null,
  employee_until: null,
  is_hidden: false,
  starts_count: 3,
  results_count: 3,
  linked_user_id: null,
  linked_username: null,
  excluded_at: null,
};

it('капитан ищет и фильтрует спортсменов, параметры уходят в API и URL', async () => {
  const queries: string[] = [];
  server.use(
    http.get(`${API}/api/admin/athletes`, ({ request }) => {
      queries.push(new URL(request.url).search);
      return HttpResponse.json([athlete]);
    }),
  );
  renderAs('captain', <AdminAthletesView />, { route: '/admin/athletes?employee_status=confirmed' });
  await screen.findByText('Иванов Иван');
  expect(queries[0]).toContain('employee_status=confirmed');

  await userEvent.type(screen.getByLabelText('Поиск по имени'), 'Иванов');
  await waitFor(() =>
    expect(queries.some((q) => q.includes('query=%D0%98%D0%B2%D0%B0%D0%BD%D0%BE%D0%B2'))).toBe(true),
  );

  await choose(screen.getByRole('combobox', { name: 'Видимость' }), 'Скрытые');
  await waitFor(() => expect(queries.some((q) => q.includes('is_hidden=true'))).toBe(true));
});

it('перевод в «бывшие» требует подтверждения и отправляет PATCH', async () => {
  let patch: unknown = null;
  server.use(
    http.get(`${API}/api/admin/athletes`, () => HttpResponse.json([athlete])),
    http.get(`${API}/api/admin/athletes/11`, () => HttpResponse.json(athlete)),
    http.patch(`${API}/api/admin/athletes/11`, async ({ request }) => {
      patch = await request.json();
      return HttpResponse.json({ ...athlete, employee_status: 'former' });
    }),
  );
  renderAs('captain', <AdminAthletesView />);
  await userEvent.click(await screen.findByRole('button', { name: 'Изменить Иванов Иван' }));
  const form = await screen.findByRole('form', { name: 'Спортсмен Иванов Иван' });
  expect(within(form).queryByRole('alert')).toBeNull();

  await choose(within(form).getByRole('combobox', { name: 'Статус сотрудника' }), 'Бывший сотрудник');
  expect((await within(form).findByRole('alert')).textContent).toContain('Перевод в «бывшие»');
  const save = within(form).getByRole('button', { name: 'Сохранить' }) as HTMLButtonElement;
  expect(save.disabled).toBe(true);

  await userEvent.click(within(form).getByLabelText('Подтверждаю перевод'));
  expect(save.disabled).toBe(false);
  await userEvent.click(save);
  await waitFor(() => expect(patch).not.toBeNull());
  expect(patch).toMatchObject({ employee_status: 'former', first_name: 'Иван', last_name: 'Иванов' });
});

it('создаёт спортсмена через POST', async () => {
  let created: unknown = null;
  server.use(
    http.get(`${API}/api/admin/athletes`, () => HttpResponse.json([])),
    http.post(`${API}/api/admin/athletes`, async ({ request }) => {
      created = await request.json();
      return HttpResponse.json({ ...athlete, id: 99 });
    }),
    http.get(`${API}/api/admin/athletes/99`, () => HttpResponse.json({ ...athlete, id: 99 })),
  );
  renderAs('admin', <AdminAthletesView />);
  await userEvent.click(await screen.findByRole('button', { name: 'Добавить спортсмена' }));
  const form = await screen.findByRole('form', { name: 'Новый спортсмен' });
  await userEvent.type(within(form).getByLabelText('Фамилия'), 'Петров');
  await userEvent.type(within(form).getByLabelText('Имя'), 'Пётр');
  await userEvent.click(within(form).getByRole('button', { name: 'Создать' }));
  await waitFor(() => expect(created).not.toBeNull());
  expect(created).toMatchObject({ first_name: 'Пётр', last_name: 'Петров', employee_status: 'presumed' });
});

it('показывает результат импорта ростера с ошибками', async () => {
  server.use(
    http.get(`${API}/api/admin/athletes`, () => HttpResponse.json([])),
    http.post(`${API}/api/admin/athletes/import`, () =>
      HttpResponse.json({ total: 10, created: 6, updated: 3, errors: ['Строка 5: нет фамилии'] }),
    ),
  );
  renderAs('admin', <AdminAthletesView />);
  const file = new File(['a;b'], 'roster.csv', { type: 'text/csv' });
  await userEvent.upload(await screen.findByLabelText('Файл ростера'), file);
  await userEvent.click(screen.getByRole('button', { name: 'Загрузить' }));
  expect(await screen.findByText('Создано: 6')).toBeTruthy();
  expect(screen.getByText('Обновлено: 3')).toBeTruthy();
  expect(screen.getByText('Всего: 10')).toBeTruthy();
  expect(screen.getByText('Строка 5: нет фамилии')).toBeTruthy();
});

it('импорт ростера отправляет multipart с файлом в поле file', async () => {
  const append = vi.spyOn(FormData.prototype, 'append');
  let contentType = '';
  server.use(
    http.get(`${API}/api/admin/athletes`, () => HttpResponse.json([])),
    http.post(`${API}/api/admin/athletes/import`, ({ request }) => {
      contentType = request.headers.get('content-type') ?? '';
      return HttpResponse.json({ total: 1, created: 1, updated: 0, errors: [] });
    }),
  );
  renderAs('admin', <AdminAthletesView />);
  const file = new File(['fio;year'], 'roster.csv', { type: 'text/csv' });
  await userEvent.upload(await screen.findByLabelText('Файл ростера'), file);
  await userEvent.click(screen.getByRole('button', { name: 'Загрузить' }));
  await screen.findByText('Создано: 1');
  expect(contentType).toContain('multipart/form-data; boundary=');
  const call = append.mock.calls.find(([name]) => name === 'file');
  expect(call?.[1]).toBe(file);
  append.mockRestore();
});

it('обычный пользователь не видит раздел', async () => {
  renderAs('user', <AdminAthletesView />);
  expect(await screen.findByText('Требуются права модератора')).toBeTruthy();
  expect(screen.queryByText('Импорт списка сотрудников')).toBeNull();
});

it('пагинация по X-Total-Count: диапазон и кнопки', async () => {
  server.use(
    http.get(`${API}/api/admin/athletes`, () =>
      HttpResponse.json([athlete], { headers: { 'X-Total-Count': '50' } }),
    ),
  );
  renderAs('captain', <AdminAthletesView />, { route: '/admin/athletes?offset=0' });
  await screen.findByText('1–1 из 50');
  expect((screen.getByRole('button', { name: 'Назад' }) as HTMLButtonElement).disabled).toBe(true);
  expect((screen.getByRole('button', { name: 'Вперёд' }) as HTMLButtonElement).disabled).toBe(false);
});

it('последняя страница: Вперёд заблокирован при полной странице', async () => {
  server.use(
    http.get(`${API}/api/admin/athletes`, () =>
      HttpResponse.json(
        Array.from({ length: 50 }, (_, i) => ({ ...athlete, id: i + 1 })),
        {
          headers: { 'X-Total-Count': '50' },
        },
      ),
    ),
  );
  renderAs('captain', <AdminAthletesView />);
  await screen.findByText('1–50 из 50');
  expect((screen.getByRole('button', { name: 'Вперёд' }) as HTMLButtonElement).disabled).toBe(true);
});

function mockDetail(over: Record<string, unknown>) {
  server.use(
    http.get(`${API}/api/admin/athletes`, () => HttpResponse.json([{ ...athlete, ...over }])),
    http.get(`${API}/api/admin/athletes/11`, () => HttpResponse.json({ ...athlete, ...over })),
  );
}

it('админ убирает спортсмена из рейтинга после подтверждения', async () => {
  let excluded = false;
  mockDetail({});
  server.use(
    http.post(`${API}/api/admin/athletes/11/exclude`, () => {
      excluded = true;
      return HttpResponse.json({ athlete_id: 11, excluded_at: '2026-12-01T00:00:00Z' });
    }),
  );
  renderAs('admin', <AdminAthletesView />);
  await userEvent.click(await screen.findByRole('button', { name: 'Изменить Иванов Иван' }));
  const form = await screen.findByRole('form', { name: 'Спортсмен Иванов Иван' });
  await userEvent.click(within(form).getByRole('button', { name: 'Убрать из рейтинга' }));
  expect(excluded).toBe(false);
  const dialog = await screen.findByRole('dialog');
  await userEvent.click(within(dialog).getByRole('button', { name: 'Убрать' }));
  await waitFor(() => expect(excluded).toBe(true));
});

it('админ возвращает убранного спортсмена, метка видна', async () => {
  let restored = false;
  mockDetail({ excluded_at: '2026-12-01T00:00:00Z' });
  server.use(
    http.post(`${API}/api/admin/athletes/11/restore`, () => {
      restored = true;
      return HttpResponse.json({ athlete_id: 11, excluded_at: null });
    }),
  );
  renderAs('admin', <AdminAthletesView />);
  expect(await screen.findByText('убран из рейтинга')).toBeTruthy();
  await userEvent.click(screen.getByRole('button', { name: 'Изменить Иванов Иван' }));
  const form = await screen.findByRole('form', { name: 'Спортсмен Иванов Иван' });
  expect(within(form).getByRole('status').textContent).toContain('Убран из рейтинга');
  await userEvent.click(within(form).getByRole('button', { name: 'Вернуть в рейтинг' }));
  await waitFor(() => expect(restored).toBe(true));
});

it('капитан не видит кнопок удаления из рейтинга', async () => {
  mockDetail({});
  renderAs('captain', <AdminAthletesView />);
  await userEvent.click(await screen.findByRole('button', { name: 'Изменить Иванов Иван' }));
  const form = await screen.findByRole('form', { name: 'Спортсмен Иванов Иван' });
  expect(within(form).queryByRole('button', { name: /рейтинг/ })).toBeNull();
});
