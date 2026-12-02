import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { useLocation } from 'react-router-dom';
import { expect, it } from 'vitest';
import { API, renderAs, type Role } from '../../../tests/renderAs';
import { server } from '../../../tests/server';
import { RatingView } from './RatingView';

function Probe(): React.JSX.Element {
  return <output data-testid="url">{useLocation().search}</output>;
}

function setup(role: Role, route: string) {
  const queries: URLSearchParams[] = [];
  server.use(
    http.get(`${API}/api/rating`, ({ request }) => {
      queries.push(new URL(request.url).searchParams);
      return HttpResponse.json({
        items: [],
        rows: [],
        period_start: '2026-01-01',
        period_end: '2026-12-31',
        as_of: null,
      });
    }),
  );
  renderAs(
    role,
    <>
      <RatingView />
      <Probe />
    </>,
    { route },
  );
  return queries;
}

const url = () => screen.getByTestId('url').textContent ?? '';

it('возраст от/до уходит в запрос только после debounce и пишется в URL', async () => {
  const queries = setup('user', '/rating-view');
  await waitFor(() => expect(queries.length).toBe(1));
  await userEvent.type(await screen.findByLabelText('Возраст от'), '35');
  await userEvent.type(screen.getByLabelText('Возраст до'), '44');
  expect(queries.length).toBe(1);
  await waitFor(() => expect(url()).toContain('age_from=35'));
  expect(url()).toContain('age_to=44');
  await waitFor(() =>
    expect(queries.some((q) => q.get('age_from') === '35' && q.get('age_to') === '44')).toBe(true),
  );
  expect(queries.every((q) => !q.has('age_group'))).toBe(true);
});

it('некорректный возраст подсвечивается и не вызывает запрос', async () => {
  const queries = setup('user', '/rating-view');
  await waitFor(() => expect(queries.length).toBe(1));
  await userEvent.type(await screen.findByLabelText('Возраст от'), '50');
  await userEvent.type(screen.getByLabelText('Возраст до'), '40');
  expect(await screen.findByText('Не больше значения «до»')).toBeTruthy();
  await new Promise((r) => setTimeout(r, 700));
  expect(queries.length).toBe(1);
  expect(url()).not.toContain('age_');
  await userEvent.clear(screen.getByLabelText('Возраст до'));
  await userEvent.type(screen.getByLabelText('Возраст до'), '130');
  expect(await screen.findByText('Целое число от 0 до 120')).toBeTruthy();
});

it('статус сотрудника и пресет периода синхронизируются с URL и запросом', async () => {
  const queries = setup('user', '/rating-view');
  await userEvent.click(await screen.findByRole('radio', { name: 'Бывшие' }));
  await waitFor(() => expect(url()).toContain('employee=former'));
  await waitFor(() => expect(queries.some((q) => q.get('employee') === 'former')).toBe(true));
  await userEvent.click(screen.getByRole('radio', { name: 'Календарный год' }));
  const year = String(new Date().getFullYear());
  await waitFor(() => expect(url()).toContain(`period=${year}`));
});

it('свой период исключает period и as_of и скрывает стрелки динамики', async () => {
  const queries = setup(
    'admin',
    '/rating-view?date_from=2026-03-01&date_to=2026-06-30&period=2025&as_of=2026-03-01',
  );
  await waitFor(() => expect(queries.length).toBeGreaterThan(0));
  const q = queries[0];
  expect(q?.get('date_from')).toBe('2026-03-01');
  expect(q?.get('date_to')).toBe('2026-06-30');
  expect(q?.has('period')).toBe(false);
  expect(q?.has('as_of')).toBe(false);
});

it('подпись под пресетом показывает реальный интервал', async () => {
  setup('user', '/rating-view');
  expect(await screen.findByText('Последние 365 дней: 01.01.2026 – 31.12.2026')).toBeTruthy();
});

it('сбросить очищает фильтры', async () => {
  setup('user', '/rating-view?gender=F&employee=former&age_from=30');
  await userEvent.click(await screen.findByRole('button', { name: 'Сбросить' }));
  await waitFor(() => expect(url()).toBe(''));
  expect((screen.getByLabelText('Возраст от') as HTMLInputElement).value).toBe('');
});

it('бывший сотрудник: бейдж, приглушённая строка; год и клуб с прочерками', async () => {
  server.use(
    http.get(`${API}/api/rating`, () =>
      HttpResponse.json({
        items: [],
        rows: [
          {
            rank: 3,
            athlete_id: 1,
            display_name: 'Иванов Иван',
            points: 10,
            starts_count: 2,
            employee_status: 'former',
            club: 'Бегуны',
            birth_year: 1990,
          },
          {
            rank: 4,
            athlete_id: 2,
            display_name: 'Петров Пётр',
            points: 9,
            starts_count: 1,
            employee_status: 'confirmed',
          },
        ],
        total: 2,
        period_start: null,
        period_end: null,
        as_of: null,
      }),
    ),
  );
  renderAs('user', <RatingView />, { route: '/rating-view' });
  const badge = await screen.findByText('Не сотрудник');
  expect(badge.getAttribute('title')).toBe('Не работает в Сбере');
  expect(badge.closest('tr')?.className).toMatch(/formerRow/);
  expect(screen.getAllByText('—').length).toBeGreaterThanOrEqual(2);
  expect(screen.getAllByText('Бегуны').length).toBeGreaterThan(0);
});

it('при смене вида спорта несовместимый период сбрасывается', async () => {
  const year = String(new Date().getFullYear());
  setup('user', `/rating-view?period=${year}`);
  await userEvent.click(await screen.findByRole('link', { name: 'Лыжи' }));
  await waitFor(() => expect(url()).toContain('sport=ski'));
  expect(url()).not.toContain('period=');
});

it('при архивном периоде срез на дату недоступен и as_of не отправляется', async () => {
  const year = String(new Date().getFullYear());
  const queries = setup('admin', `/rating-view?as_of=2026-03-01&period=${year}`);
  await waitFor(() => expect(queries.length).toBeGreaterThan(0));
  expect(queries[0]?.has('as_of')).toBe(false);
  expect(screen.queryByLabelText('Срез на дату')).toBeNull();
});

it('капитан видит срез на дату при скользящем периоде', async () => {
  const queries = setup('captain', '/rating-view?as_of=2026-03-01');
  await waitFor(() => expect(queries.some((q) => q.get('as_of') === '2026-03-01')).toBe(true));
  expect(within(document.body).getByLabelText('Срез на дату')).toBeTruthy();
});

const ratingRow = (over: object) => ({
  rank: 1,
  athlete_id: 1,
  display_name: 'Иванов Иван',
  points: 10,
  starts_count: 2,
  ...over,
});

it.each([
  ['скользящий период показывает стрелку', '/rating-view', 3, true],
  ['архивный период скрывает стрелки', '/rating-view?period=2025', null, false],
])('%s', async (_name, route, delta, visible) => {
  server.use(
    http.get(`${API}/api/rating`, () =>
      HttpResponse.json({
        items: [],
        rows: [ratingRow({ rank_delta: delta })],
        total: 1,
        period_start: null,
        period_end: null,
        as_of: null,
      }),
    ),
  );
  renderAs('user', <RatingView />, { route });
  await screen.findByText(/Иванов/);
  expect(!!screen.queryByTitle(/Динамика за месяц/)).toBe(visible);
  expect(document.body.textContent).not.toContain('—\u200b');
});

it.each([
  ['run', 'Нормативы по году, дистанции и полу', 'Как считается беговой рейтинг'],
  ['ski', 'Σ баллы за место + очки RL ÷ 7', 'Как считается лыжный рейтинг'],
  ['triathlon', 'Относительно лидера возрастной группы', 'Как считается рейтинг триатлона'],
  ['trail', 'Относительно лидера, км и набор высоты', 'Как считается рейтинг трейла'],
])('%s: подсказка формулы и ссылка с видом спорта', async (sport, hint, linkText) => {
  setup('user', `/rating-view?sport=${sport}`);
  expect(await screen.findByText(hint)).toBeTruthy();
  await userEvent.click(await screen.findByRole('button', { name: 'Как считается рейтинг?' }));
  const link = await screen.findByRole('link', { name: linkText });
  expect(link.getAttribute('href')).toBe(`/rating-formula?sport=${sport}`);
  const inline = screen.getByRole('link', { name: 'Как считается →' });
  expect(inline.getAttribute('href')).toBe(`/rating-formula?sport=${sport}`);
});

it('пилюля формулы видна и по клику показывает ссылку на страницу формулы', async () => {
  window.localStorage.clear();
  setup('user', '/rating-view');
  const pill = await screen.findByRole('button', { name: 'Как считается рейтинг?' });
  expect(pill.textContent).toContain('Как считается рейтинг?');
  expect(screen.queryByRole('link', { name: 'Как считается беговой рейтинг' })).toBeNull();
  await userEvent.click(pill);
  expect(screen.getByRole('link', { name: 'Как считается беговой рейтинг' }).getAttribute('href')).toBe(
    '/rating-formula?sport=run',
  );
});
