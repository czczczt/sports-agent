import type { AthleteResultItem } from '@/shared/api';
import { screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { expect, it } from 'vitest';
import { renderAs } from '../../../tests/renderAs';
import { AthleteResults } from './AthleteResults';

const base: AthleteResultItem = {
  result_id: 1,
  event_id: 1,
  event_title: 'Ironstar',
  event_date: '2026-06-01',
  source_name: 'russiarunning',
  race_id: 3,
  distance_name: 'Олимпийская',
  time_formatted: '02:00:00',
  pace_formatted: '-',
  status: 'FIN',
  place_abs: 5,
  total_participants: 50,
  sport: 'triathlon',
  rating_points: 2400,
  rating_breakdown: {
    sport: 'triathlon',
    r_max: 2500,
    time_s: 7200,
    leader_time_s: 6600,
    median_time_s: 7800,
    b_med: 20,
    k: 1,
    group: 'M 30-34',
    group_size: 45,
  },
};

it('показывает вид спорта результата и разбивку баллов триатлона', async () => {
  renderAs('user', <AthleteResults athleteId={1} results={[base]} />);
  const summary = (await screen.findAllByText('Как посчитано'))[0] as HTMLElement;
  expect(screen.queryByText(/· Бег/)).toBeNull();
  expect(screen.getAllByText(/Триатлон · Олимпийская/).length).toBeGreaterThan(0);
  const body = summary.closest('details') as HTMLElement;
  expect(within(body).getByText('(Rmax × (1 − (Tа − Tл) / Tл) + Bmed) × K')).toBeTruthy();
  expect(within(body).getByText('M 30-34, 45 чел.')).toBeTruthy();
  expect(within(body).getByText('Kdist').nextSibling?.textContent).toBe('1');
});

it('без баллов разбивка не показывается', async () => {
  renderAs('user', <AthleteResults athleteId={1} results={[{ ...base, rating_points: null }]} />);
  await screen.findAllByText('Ironstar');
  expect(screen.queryByText('Как посчитано')).toBeNull();
});

it('фильтрует результаты по виду спорта и пересчитывает счётчик', async () => {
  const run: AthleteResultItem = {
    ...base,
    result_id: 2,
    sport: 'run',
    event_title: 'Забег',
    rating_breakdown: null,
  };
  renderAs('user', <AthleteResults athleteId={1} results={[base, run, { ...run, result_id: 3 }]} />);
  const head = (await screen.findByRole('heading', { name: 'Результаты' })).parentElement as HTMLElement;
  expect(within(head).getByText('3')).toBeTruthy();
  await userEvent.click(screen.getByRole('radio', { name: 'Триатлон' }));
  expect(within(head).getByText('1')).toBeTruthy();
  expect(screen.queryByText('Забег')).toBeNull();
  await userEvent.click(screen.getByRole('radio', { name: 'Все' }));
  expect(within(head).getByText('3')).toBeTruthy();
});
