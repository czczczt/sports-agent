import type { DynamicsPoint } from '@/shared/api';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { expect, it, vi } from 'vitest';
import { ThemeProvider } from '@/shared/theme';
import { PaceCard } from './PaceCard';

vi.mock('./PaceChart', () => ({
  PaceChart: ({ series }: { series: { id: string; points: unknown[] } }) => (
    <div data-testid="chart">
      {series.id}:{series.points.length}
    </div>
  ),
  shortDistance: () => '',
}));

const point = (over: Partial<DynamicsPoint>): DynamicsPoint => ({
  date: '2026-01-01',
  event_title: 'Старт',
  distance_name: 'Спринт',
  time_s: 4000,
  time_formatted: '01:06:40',
  pace_formatted: '-',
  pace_s_per_km: null,
  ...over,
});

const show = (data: DynamicsPoint[]) =>
  render(
    <ThemeProvider>
      <PaceCard data={data} />
    </ThemeProvider>,
  );

it('для триатлета рисует серию «Бег» по умолчанию и переключает дисциплины', async () => {
  show([point({ swim_s_per_100m: 110, bike_kmh: 33, run_s_per_km: 270 })]);
  expect(screen.getByTestId('chart').textContent).toBe('run:1');
  await userEvent.click(screen.getByRole('radio', { name: 'Вело' }));
  expect(screen.getByTestId('chart').textContent).toBe('bike:1');
});

it('без точек темпа показывает пустое состояние вместо осей', () => {
  show([point({})]);
  expect(screen.getByText('Недостаточно данных о темпе')).toBeTruthy();
  expect(screen.queryByTestId('chart')).toBeNull();
  expect(screen.queryByRole('button', { name: /Развернуть/ })).toBeNull();
});

it('бегуну показывает единственную серию без переключателя', () => {
  show([point({ pace_s_per_km: 300, norm_distance: '10000m' })]);
  expect(screen.getByTestId('chart').textContent).toBe('races:1');
  expect(screen.queryByRole('radiogroup')).toBeNull();
});
