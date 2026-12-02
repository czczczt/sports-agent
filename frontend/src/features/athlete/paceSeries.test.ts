import type { DynamicsPoint } from '@/shared/api';
import { expect, it } from 'vitest';
import { buildPaceGroups } from './paceSeries';

const point = (over: Partial<DynamicsPoint>): DynamicsPoint => ({
  date: '2026-01-01',
  event_title: 'Старт',
  distance_name: '10 км',
  time_s: 3000,
  time_formatted: '50:00',
  pace_formatted: '05:00 /км',
  pace_s_per_km: 300,
  ...over,
});

it('разводит 100 м и марафон по разным сериям и держит старты с пустым значением', () => {
  const groups = buildPaceGroups([
    point({ norm_distance: '100m', distance_name: '100 м', pace_s_per_km: 200 }),
    point({ norm_distance: 'marathon', distance_name: 'Марафон', pace_s_per_km: null }),
    point({ norm_distance: 'marathon', date: '2026-02-01', pace_s_per_km: 330 }),
  ]);
  expect(groups.map((g) => g.id)).toEqual(['run']);
  const series = groups[0]?.series ?? [];
  expect(series.map((s) => s.label)).toEqual(['42 км', '100 м']);
  const marathon = series[0];
  expect(marathon?.points).toHaveLength(2);
  expect(marathon?.points.map((p) => marathon.value(p))).toEqual([null, 330]);
});

it('триатлон: вело не разворачивается, плавание и бег разворачиваются', () => {
  const groups = buildPaceGroups([
    point({ swim_s_per_100m: 110, bike_kmh: 33, run_s_per_km: null }),
    point({ pace_s_per_km: 280 }),
  ]);
  expect(groups.map((g) => g.id)).toEqual(['tri', 'run']);
  const tri = groups[0]?.series ?? [];
  expect(tri.map((s) => [s.id, s.reverse])).toEqual([
    ['swim', true],
    ['bike', false],
    ['run', true],
  ]);
  expect(tri[2]?.value(tri[2].points[0] as DynamicsPoint)).toBeNull();
});
