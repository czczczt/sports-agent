import { screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { afterEach, expect, it, vi } from 'vitest';
import { API, choose, renderAs } from '../../../tests/renderAs';
import { server } from '../../../tests/server';
import { AdminRaceTools } from './AdminRaceTools';

afterEach(() => vi.restoreAllMocks());

const PREVIEW = `${API}/api/admin/races/5/manual-import/preview`;
const CONFIRM = `${API}/api/admin/races/5/manual-import/confirm`;

const preview = (over: Record<string, unknown> = {}) => ({
  file_name: 'protocol.csv',
  columns: ['Имя', 'Время'],
  mapping: { Имя: 'full_name', Время: 'finish_time' },
  mapping_source: 'auto',
  missing_required: [],
  rows_total: 2,
  rows_valid: 2,
  preview_rows: [
    {
      line: 2,
      place: 1,
      place_gender: 1,
      bib: '7',
      full_name: 'Иванов Иван',
      birth_year: 1990,
      gender: 'M',
      club: 'Клуб',
      city: 'Москва',
      status: 'FIN',
      finish_time_s: 2710,
      external_participant_id: 'x1',
    },
  ],
  errors: [],
  errors_total: 0,
  warnings: [{ row: 3, field: 'club', message: 'клуб не указан' }],
  warnings_total: 1,
  validation_ok: true,
  validation_error: null,
  linking: { linked: 1, ambiguous: 0, new_athletes: 1, unlinked: 0 },
  existing: { manual_rows: 0, foreign_rows: 0 },
  can_confirm: true,
  draft_token: 'tok',
  expires_at: '2030-01-01T10:00:00Z',
  ...over,
});

const result = (over: Record<string, unknown> = {}) => ({
  race_id: 5,
  imported_rows: 2,
  removed_rows: 1,
  total_count: 2,
  linked_rows: 1,
  rating_recalculated: true,
  rating_version_id: 9,
  replayed: false,
  ...over,
});

async function pickFile() {
  renderAs('admin', <AdminRaceTools raceId={5} sport="run" />);
  await screen.findByRole('heading', { name: 'Управление дистанцией' });
  const input = screen.getByLabelText('Файл протокола') as HTMLInputElement;
  await userEvent.upload(input, new File(['a'], 'protocol.csv', { type: 'text/csv' }));
}

const confirmButton = () => screen.getByRole('button', { name: 'Подтвердить импорт' }) as HTMLButtonElement;

it('предпросмотр, затем подтверждение показывает итог', async () => {
  server.use(
    http.post(PREVIEW, () => HttpResponse.json(preview())),
    http.post(CONFIRM, async ({ request }) => {
      expect(await request.json()).toEqual({ draft_token: 'tok' });
      return HttpResponse.json(result());
    }),
  );
  await pickFile();
  const table = await screen.findByRole('table', { name: 'Предпросмотр протокола' });
  expect(within(table).getByText('Иванов Иван')).toBeTruthy();
  expect(within(table).getByText('45:10')).toBeTruthy();
  expect(screen.getByText('Колонки определены автоматически')).toBeTruthy();
  expect(screen.getByText('Предупреждения: 1')).toBeTruthy();
  expect(screen.getByText(/Черновик действует до/)).toBeTruthy();
  await userEvent.click(confirmButton());
  expect(await screen.findByText(/Импортировано строк: 2/)).toBeTruthy();
  expect(screen.getByText('Рейтинг пересчитан: да')).toBeTruthy();
  expect(screen.queryByText(/уже был выполнен/)).toBeNull();
});

it('повторный результат помечается как replayed', async () => {
  server.use(
    http.post(PREVIEW, () => HttpResponse.json(preview())),
    http.post(CONFIRM, () => HttpResponse.json(result({ replayed: true, rating_recalculated: false }))),
  );
  await pickFile();
  await screen.findByRole('table', { name: 'Предпросмотр протокола' });
  await userEvent.click(confirmButton());
  expect(await screen.findByText(/уже был выполнен ранее/)).toBeTruthy();
  expect(screen.getByText('Рейтинг пересчитан: нет')).toBeTruthy();
});

it('смена сопоставления отправляет mapping с тем же файлом', async () => {
  // jsdom-FormData не читается из тела запроса в MSW, поэтому перехватываем append
  const sent: [string, FormDataEntryValue][] = [];
  const append = FormData.prototype.append;
  vi.spyOn(FormData.prototype, 'append').mockImplementation(function (this: FormData, name, value) {
    sent.push([name, value as FormDataEntryValue]);
    return (append as (n: string, v: unknown) => void).call(this, name, value);
  });
  let calls = 0;
  server.use(
    http.post(PREVIEW, () => {
      calls += 1;
      return HttpResponse.json(
        calls === 1
          ? preview({ missing_required: ['place'] })
          : preview({ mapping_source: 'manual', mapping: { Имя: 'full_name', Время: 'place' } }),
      );
    }),
  );
  await pickFile();
  expect((await screen.findByRole('alert')).textContent).toContain('Место');
  expect(sent.map(([name]) => name)).toEqual(['file']);
  await choose(screen.getByRole('combobox', { name: 'Поле для колонки Время' }), 'Место');
  await userEvent.click(screen.getByRole('button', { name: 'Обновить предпросмотр' }));
  await screen.findByText('Колонки заданы вручную');
  expect(sent.map(([name]) => name)).toEqual(['file', 'file', 'mapping']);
  expect((sent[1]?.[1] as File).name).toBe('protocol.csv');
  expect(JSON.parse(String(sent[2]?.[1]))).toEqual({ Имя: 'full_name', Время: 'place' });
});

it('can_confirm=false блокирует подтверждение и показывает причину', async () => {
  server.use(
    http.post(PREVIEW, () =>
      HttpResponse.json(
        preview({
          can_confirm: false,
          draft_token: null,
          validation_ok: false,
          validation_error: 'Дубли мест',
        }),
      ),
    ),
  );
  await pickFile();
  expect(await screen.findByText('Дубли мест')).toBeTruthy();
  expect(confirmButton().disabled).toBe(true);
});

it.each([
  [413, 'Файл слишком большой'],
  [415, 'Неподдерживаемый тип файла'],
])('предпросмотр: статус %i даёт понятное сообщение', async (status, text) => {
  server.use(http.post(PREVIEW, () => HttpResponse.json({ detail: 'x' }, { status })));
  await pickFile();
  expect((await screen.findByRole('alert')).textContent).toContain(text);
});

it('409 при подтверждении объясняет про чужие строки', async () => {
  server.use(
    http.post(PREVIEW, () => HttpResponse.json(preview())),
    http.post(CONFIRM, () => HttpResponse.json({ detail: 'foreign' }, { status: 409 })),
  );
  await pickFile();
  await screen.findByRole('table', { name: 'Предпросмотр протокола' });
  await userEvent.click(confirmButton());
  expect((await screen.findByRole('alert')).textContent).toContain(
    'В забеге есть строки из других источников или старой загрузки. Админ может удалить протокол и повторить',
  );
});

it('410 возвращает к выбору файла с сообщением', async () => {
  server.use(
    http.post(PREVIEW, () => HttpResponse.json(preview())),
    http.post(CONFIRM, () => HttpResponse.json({ detail: 'expired' }, { status: 410 })),
  );
  await pickFile();
  await screen.findByRole('table', { name: 'Предпросмотр протокола' });
  await userEvent.click(confirmButton());
  expect(await screen.findByText(/Черновик истёк/)).toBeTruthy();
  expect(screen.queryByRole('table', { name: 'Предпросмотр протокола' })).toBeNull();
  expect(screen.queryByRole('button', { name: 'Подтвердить импорт' })).toBeNull();
});

it('капитан своего вида видит импорт, но не удаление протокола', async () => {
  renderAs('captain', <AdminRaceTools raceId={5} sport="trail" />, { sports: ['trail'] });
  await screen.findByRole('heading', { name: 'Управление дистанцией' });
  expect(screen.getByLabelText('Файл протокола')).toBeTruthy();
  expect(screen.queryByRole('button', { name: 'Удалить протокол' })).toBeNull();
});
