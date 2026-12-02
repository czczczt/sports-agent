import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { useLocation } from 'react-router-dom';
import { expect, it } from 'vitest';
import { API, choose, renderAs, type Role } from '../../../tests/renderAs';
import { server } from '../../../tests/server';
import { RatingView } from './RatingView';
import { periodOptions } from './periods';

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

it('возрастная группа 60+ кодируется в URL запроса как 60%2B', async () => {
  const raw: string[] = [];
  server.use(
    http.get(`${API}/api/rating`, ({ request }) => {
      raw.push(request.url);
      return HttpResponse.json({ items: [], rows: [], period_start: null, period_end: null, as_of: null });
    }),
  );
  renderAs('user', <RatingView />, { route: '/rating-view?age_group=60%2B' });
  await waitFor(() => expect(raw.length).toBeGreaterThan(0));
  expect(raw[0]).toContain('age_group=60%2B');
  expect(raw[0]).not.toContain('age_group=60+');
});

it('отправляет age_group и period в запрос и показывает период из ответа', async () => {
  const year = String(new Date().getFullYear());
  const queries = setup('user', `/rating-view?age_group=60%2B&period=${year}`);
  await waitFor(() => expect(queries.length).toBeGreaterThan(0));
  expect(queries[0]?.get('age_group')).toBe('60+');
  expect(queries[0]?.get('period')).toBe(year);
  expect(await screen.findByText(/01\.01\.2026 — 31\.12\.2026/)).toBeTruthy();
});

it('без новых параметров запрос прежний', async () => {
  const queries = setup('user', '/rating-view');
  await waitFor(() => expect(queries.length).toBeGreaterThan(0));
  expect(queries[0]?.has('age_group')).toBe(false);
  expect(queries[0]?.has('period')).toBe(false);
});

it('выбор возрастной группы и периода синхронизируется с URL', async () => {
  const queries = setup('user', '/rating-view');
  await choose(await screen.findByRole('combobox', { name: 'Возрастная группа' }), '40-49');
  await waitFor(() => expect(url()).toContain('age_group=40-49'));
  await waitFor(() => expect(queries.some((q) => q.get('age_group') === '40-49')).toBe(true));
  const year = periodOptions('run')[1]?.value ?? '';
  await choose(screen.getByRole('combobox', { name: 'Период' }), `${year} год`);
  await waitFor(() => expect(url()).toContain(`period=${year}`));
});

it('при смене вида спорта несовместимый период сбрасывается', async () => {
  const year = String(new Date().getFullYear());
  setup('user', `/rating-view?period=${year}`);
  await userEvent.click(await screen.findByRole('link', { name: 'Лыжи' }));
  await waitFor(() => expect(url()).toContain('sport=ski'));
  expect(url()).not.toContain('period=');
});

it('архивный период блокирует срез на дату с подсказкой и не отправляет as_of', async () => {
  const year = String(new Date().getFullYear());
  const queries = setup('admin', `/rating-view?as_of=2026-03-01&period=${year}`);
  await waitFor(() => expect(queries.length).toBeGreaterThan(0));
  expect(queries[0]?.has('as_of')).toBe(false);
  const control = await screen.findByLabelText('Срез на дату');
  expect((control as HTMLInputElement).disabled).toBe(true);
  expect(screen.getByText('Срез на дату недоступен для архивного периода')).toBeTruthy();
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
