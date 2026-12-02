import type { AthleteResultItem } from '@/shared/api';
import { screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { expect, it } from 'vitest';
import { renderAs } from '../../../tests/renderAs';
import { ResultCard } from './ResultCard';

const triathlon: AthleteResultItem = {
  result_id: 1,
  event_id: 1,
  event_title: 'Ironstar',
  event_date: '2026-06-01',
  source_name: 'russiarunning',
  race_id: 3,
  distance_name: 'Спринт',
  time_formatted: '01:17:07',
  pace_formatted: '-',
  status: 'FIN',
  place_abs: 83,
  total_participants: 355,
  sport: 'triathlon',
  rating_points: 929.3,
  discipline_pace: { swim_s_per_100m: 112, bike_kmh: 32.4, run_s_per_km: null },
  splits: [
    { code: 'swim', time_s: 900 },
    { code: 't1', time_s: 60 },
    { code: 'bike', time_s: 2400 },
    { code: 't2', time_s: 40 },
    { code: 'run', time_s: 1227 },
  ],
  rating_breakdown: {
    sport: 'triathlon',
    r_max: 1250,
    time_s: 4627,
    leader_time_s: 3674,
    median_time_s: 4729,
    b_med: 3.4,
    k: 1,
    bgr: 1,
    kdist: 1,
    group: 'M 30-34',
    group_size: 45,
  },
};

const render = (r: AthleteResultItem) =>
  renderAs(
    'user',
    <ul>
      <ResultCard result={r} athleteId={1} />
    </ul>,
  );

it('карточка показывает плитки, место «из N» и только известные темпы этапов', async () => {
  render(triathlon);
  expect(await screen.findByText('Ironstar')).toBeTruthy();
  expect(screen.getByText('929,3')).toBeTruthy();
  expect(screen.getByText(/из 355/)).toBeTruthy();
  expect(screen.getByText('1:52 /100 м')).toBeTruthy();
  expect(screen.getByText('32,4 км/ч')).toBeTruthy();
  expect(screen.queryByText('Бег')).toBeNull();
  expect(screen.queryByText('-')).toBeNull();
});

it('беговая строка без темпа не показывает пилюль и заглушек', async () => {
  render({ ...triathlon, sport: 'run', discipline_pace: null, rating_breakdown: null, splits: null });
  await screen.findByText('Ironstar');
  expect(screen.queryByText('Темп')).toBeNull();
  expect(screen.queryByRole('button', { name: /расчёт баллов/ })).toBeNull();
});

it('беговая строка показывает один темп', async () => {
  render({ ...triathlon, sport: 'run', pace_formatted: '04:23 /км', rating_breakdown: null, splits: null });
  expect(await screen.findByText('4:23 /км')).toBeTruthy();
  expect(screen.getByText('Темп')).toBeTruthy();
});

it('Шапка карточки раскрывает четыре шага триатлона без Bgr и Kdist', async () => {
  render(triathlon);
  const toggle = await screen.findByRole('button', { name: 'Показать расчёт баллов' });
  expect(toggle.getAttribute('aria-expanded')).toBe('false');
  await userEvent.click(toggle);
  expect(toggle.getAttribute('aria-expanded')).toBe('true');
  expect(toggle.getAttribute('aria-label')).toBe('Скрыть расчёт баллов');
  expect(screen.getByText('Как посчитаны баллы: четыре шага')).toBeTruthy();
  expect(screen.getByText('1 250')).toBeTruthy();
  expect(screen.getByText('−25,9%')).toBeTruthy();
  expect(screen.getByText('+3,4')).toBeTruthy();
  expect(screen.getByText('929,3 из максимума 1 250')).toBeTruthy();
  expect(screen.getByText(/Баллы = 1 250 × \(1 − 0,259\) = 925,8/)).toBeTruthy();
  expect(screen.queryByText(/Коэффициент старта/)).toBeNull();
  expect(screen.queryByText(/Bgr|Kdist/)).toBeNull();
  expect(screen.getByRole('region', { name: 'Этапы' })).toBeTruthy();
  const group = screen.getByRole('region', { name: 'Группа М 30–34, 45 человек' });
  expect(within(group).getByText('1:01:14')).toBeTruthy();
});

it('K, Bgr и Kdist показываются только если отличаются от 1', async () => {
  const b = { ...triathlon.rating_breakdown, k: 1.1, bgr: 1.2, kdist: 0.9 };
  render({ ...triathlon, rating_breakdown: b });
  await userEvent.click(await screen.findByRole('button', { name: 'Показать расчёт баллов' }));
  expect(screen.getByText('Коэффициент старта K = 1,1')).toBeTruthy();
  expect(screen.getByText(/Bgr = 1,2, Kdist = 0,9/)).toBeTruthy();
});

it('«Показать формулу» раскрывает формулу с max(0, …)', async () => {
  render(triathlon);
  await userEvent.click(await screen.findByRole('button', { name: 'Показать расчёт баллов' }));
  await userEvent.click(screen.getByRole('button', { name: 'Показать формулу' }));
  expect(screen.getByText('max(0, (Rmax × (1 − (Tа − Tл) / Tл) + Bmed) × K)')).toBeTruthy();
});

it('без бонуса пишет, что вы не быстрее медианы', async () => {
  const b = { ...triathlon.rating_breakdown, b_med: 0, median_time_s: 4000 };
  render({ ...triathlon, rating_breakdown: b });
  await userEvent.click(await screen.findByRole('button', { name: 'Показать расчёт баллов' }));
  expect(screen.getByText('Вы не быстрее медианы группы: бонус 0')).toBeTruthy();
});

it('клик по названию старта не раскрывает расчёт, клик по шапке раскрывает', async () => {
  render(triathlon);
  const toggle = await screen.findByRole('button', { name: 'Показать расчёт баллов' });
  await userEvent.click(screen.getByText('01:17:07'));
  expect(toggle.getAttribute('aria-expanded')).toBe('true');
  await userEvent.click(toggle);
  expect(toggle.getAttribute('aria-expanded')).toBe('false');
});

it('строка только со сплитами раскрывается той же кнопкой', async () => {
  render({ ...triathlon, rating_points: null, rating_breakdown: null });
  await userEvent.click(await screen.findByRole('button', { name: 'Показать расчёт баллов' }));
  expect(screen.getAllByText('Плавание').length).toBeGreaterThan(1);
});

it('три места: пол и возраст с группой, прочерк без среза', () => {
  const { unmount } = renderAs(
    'user',
    <ResultCard result={{ ...triathlon, place_gender: 12, place_age: 3, age_group: 'М40' }} athleteId={1} />,
  );
  expect(screen.getByText(/пол 12 · возр\. 3 \(М40\)/)).toBeTruthy();
  unmount();
  renderAs('user', <ResultCard result={triathlon} athleteId={1} />);
  expect(screen.getByText(/пол — · возр\. —/)).toBeTruthy();
});
