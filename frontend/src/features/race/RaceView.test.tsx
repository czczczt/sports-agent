import type { RacePage, RaceProtocolItem } from '@/shared/api';
import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { expect, it } from 'vitest';
import { API, renderAs, type Role } from '../../../tests/renderAs';
import { server } from '../../../tests/server';
import { RaceView } from './RaceView';

const row = (over: Partial<RaceProtocolItem>): RaceProtocolItem => ({
  result_id: 1,
  athlete_id: 10,
  bib: 101,
  full_name_raw: 'Иванов Иван',
  club_raw: null,
  place_abs: 1,
  time_formatted: '0:40:00',
  pace_formatted: '4:00',
  status: 'FIN',
  ...over,
});

const page = (over: Partial<RacePage>): RacePage => ({
  race: { id: 5, event_id: 1, name_raw: '10 км' },
  results: [],
  rating_leaders: [],
  finishers_count: 120,
  sber_finishers_count: 3,
  ...over,
});

function open(role: Role, data: RacePage, route = '/races-view/5') {
  const queries: URLSearchParams[] = [];
  server.use(
    http.get(`${API}/api/races/5`, ({ request }) => {
      queries.push(new URL(request.url).searchParams);
      return HttpResponse.json(data);
    }),
  );
  renderAs(role, <RaceView raceId={5} />, { route });
  return queries;
}

it('user: счётчики, только сотрудники и без клуба', async () => {
  open('user', page({ results: [row({}), row({ result_id: 2, athlete_id: 11, full_name_raw: 'Петров Пётр' })] }));
  expect((await screen.findAllByText('Иванов Иван'))[0]?.closest('a')?.getAttribute('href')).toBe(
    '/athletes-view/10',
  );
  expect(screen.getByText('120')).toBeTruthy();
  expect(screen.getByText('Всего финишировало')).toBeTruthy();
  expect(screen.getByText('Сотрудников Сбера')).toBeTruthy();
  expect(screen.getByText('3')).toBeTruthy();
  expect(screen.queryByText('Участник', { selector: 'span' })).toBeNull();
});

it('null-счётчики показываются как прочерк', async () => {
  open('user', page({ finishers_count: null, sber_finishers_count: null }));
  await screen.findByText('Сотрудников Сбера');
  expect(screen.getAllByText('—').length).toBeGreaterThanOrEqual(2);
});

it('user: пустой протокол объясняет скрытие сторонних участников', async () => {
  open('user', page({ sber_finishers_count: 0 }));
  expect(
    await screen.findByText(/Сторонние участники скрыты в соответствии с политикой ПДн/),
  ).toBeTruthy();
});

it('captain: строки не-сотрудников приглушены и без ссылки', async () => {
  open(
    'captain',
    page({
      results: [
        row({}),
        row({ result_id: 2, athlete_id: null, full_name_raw: 'Участник', club_raw: 'Бегуны', bib: 202 }),
      ],
    }),
  );
  const outsider = (await screen.findAllByText('Участник', { selector: 'span' }))[0] as HTMLElement;
  expect(outsider.closest('a')).toBeNull();
  expect(outsider.className).toContain('muted');
  expect(screen.getAllByText(/Бегуны/).length).toBeGreaterThan(0);
});

it('captain: пустой протокол без текста про ПДн', async () => {
  open('captain', page({}));
  expect(await screen.findByText('Протокол пуст.')).toBeTruthy();
});

it('поиск по фамилии и номеру уходит в запрос', async () => {
  const queries = open('user', page({ results: [row({})] }));
  await screen.findAllByText('Иванов Иван');
  await userEvent.type(screen.getByRole('searchbox', { name: 'Поиск в протоколе' }), '101');
  await userEvent.click(screen.getByRole('button', { name: 'Найти' }));
  await waitFor(() => expect(queries.some((q) => q.get('search') === '101')).toBe(true));
});

it('pinned_athlete_result и athlete_result равны null: страница без ошибки и подсветки', async () => {
  open(
    'user',
    page({ results: [row({})], pinned_athlete_result: null }),
    '/races-view/5?athlete_id=99',
  );
  await screen.findAllByText('Иванов Иван');
  expect(document.querySelector('.me-row')).toBeNull();
  expect(screen.queryByRole('alert')).toBeNull();
});
