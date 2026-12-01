import { expect, it } from 'vitest';
import { describeBreakdown } from './breakdown';

const labels = (view: ReturnType<typeof describeBreakdown>) =>
  Object.fromEntries(view.params.map((p) => [p.label, p.value]));

it('бег: норматив и время', () => {
  const view = describeBreakdown('run', {
    sport: 'run',
    norm_value: 2400,
    norm_unit: 's',
    norm_year: 2026,
    time_s: 2500,
    time_kind: 'chip',
  });
  expect(view.formula).toBe('норматив / время × 1000');
  expect(labels(view)).toEqual({ Норматив: '40:00 (2026)', Время: '41:40 (чип)' });
});

it('лыжи: место и N', () => {
  const view = describeBreakdown('ski', { sport: 'ski', place: 3, finishers_count: 40 });
  expect(view.formula).toBe('100 × (N − место + 1) / N');
  expect(labels(view)).toEqual({ Место: '3', 'N финишёров': '40' });
});

it('лыжи: строка Russialoppet для серии RL', () => {
  const view = describeBreakdown('ski', { sport: 'ski', formula: '1524 / 7' });
  expect(view.formula).toBe('Очки Russialoppet 1\u00a0524 ÷ 7');
  expect(view.params).toEqual([]);
});

it('триатлон: все компоненты, Bgr и Kdist по умолчанию 1', () => {
  const view = describeBreakdown('triathlon', {
    sport: 'triathlon',
    r_max: 2500,
    time_s: 7200,
    leader_time_s: 6600,
    median_time_s: 7800,
    b_med: 20,
    k: 1.1,
    group: 'M 30-34',
    group_size: 45,
  });
  expect(view.formula).toBe('(Rmax × (1 − (Tа − Tл) / Tл) + Bmed) × K');
  expect(labels(view)).toEqual({
    Rmax: '2\u00a0500',
    Tа: '2:00:00',
    Tл: '1:50:00',
    Tмед: '2:10:00',
    Bmed: '20',
    K: '1,1',
    Bgr: '1',
    Kdist: '1',
    Группа: 'M 30-34, 45 чел.',
  });
});

it('трейл: км, D+ и Rmax', () => {
  const view = describeBreakdown('trail', {
    sport: 'trail',
    distance_km: 42.2,
    elevation_gain_m: 1800,
    r_max: 600.2,
    time_s: 18000,
    leader_time_s: 16000,
    median_time_s: 20000,
    b_med: 0,
  });
  const l = labels(view);
  expect(l['Км']).toBe('42,2');
  expect(l['D+']).toBe('1\u00a0800 м');
  expect(l['Rmax']).toBe('600,2');
  expect(l['Группа']).toBeUndefined();
});

it('эстафета: этапы, тип команды, баллы команды и доля', () => {
  const view = describeBreakdown('triathlon', {
    sport: 'triathlon',
    relay: true,
    legs: 2,
    team_type: 'mix',
    team_points: 1800,
    points: 1200,
    r_max: 2500,
  });
  expect(view.formula).toContain('баллы команды × этапы / 3');
  const l = labels(view);
  expect(l['Этапов']).toBe('2 из 3');
  expect(l['Тип команды']).toBe('Смешанная');
  expect(l['Баллы команды']).toBe('1\u00a0800,0');
  expect(l['Доля участника']).toBe('1\u00a0200,0');
});
