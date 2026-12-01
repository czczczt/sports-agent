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

it('архивный период скрывает срез на дату и не отправляет as_of', async () => {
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
