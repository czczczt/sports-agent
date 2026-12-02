import type { DynamicsPoint } from '@/shared/api';
import { fixed1, paceMs } from '@/shared/lib';
import { shortDistance } from './PaceChart';

export interface PaceSeries {
  id: string;
  label: string;
  valueLabel: string;
  axisTitle: string;
  points: DynamicsPoint[];
  value: (p: DynamicsPoint) => number | null;
  tick: (v: number) => string;
  format: (v: number) => string;
  reverse: boolean;
}

export interface PaceGroup {
  id: 'tri' | 'run';
  label: string;
  series: PaceSeries[];
}

const isTri = (p: DynamicsPoint) => p.swim_s_per_100m != null || p.bike_kmh != null || p.run_s_per_km != null;

const positive = (v?: number | null) => (v && v > 0 ? v : null);

function triSeries(points: DynamicsPoint[]): PaceSeries[] {
  return [
    {
      id: 'swim',
      label: 'Плавание',
      valueLabel: 'Темп',
      axisTitle: 'Темп, мин/100 м',
      points,
      value: (p) => positive(p.swim_s_per_100m),
      tick: paceMs,
      format: (v) => `${paceMs(v)} /100 м`,
      reverse: true,
    },
    {
      id: 'bike',
      label: 'Вело',
      valueLabel: 'Скорость',
      axisTitle: 'Скорость, км/ч',
      points,
      value: (p) => positive(p.bike_kmh),
      tick: fixed1,
      format: (v) => `${fixed1(v)} км/ч`,
      reverse: false,
    },
    {
      id: 'run',
      label: 'Бег',
      valueLabel: 'Темп',
      axisTitle: 'Темп, мин/км',
      points,
      value: (p) => positive(p.run_s_per_km),
      tick: paceMs,
      format: (v) => `${paceMs(v)} /км`,
      reverse: true,
    },
  ];
}

function runSeries(points: DynamicsPoint[]): PaceSeries[] {
  const classes = new Map<string, DynamicsPoint[]>();
  for (const p of points) {
    const key = p.norm_distance || `name:${p.distance_name}`;
    classes.set(key, [...(classes.get(key) ?? []), p]);
  }
  return [...classes.entries()]
    .sort((a, b) => b[1].length - a[1].length)
    .map(([key, list]) => ({
      id: `class:${key}`,
      label: list[0] ? shortDistance(list[0]) || key : key,
      valueLabel: 'Темп',
      axisTitle: 'Темп, мин/км',
      points: list,
      value: (p) => positive(p.pace_s_per_km),
      tick: paceMs,
      format: (v) => `${paceMs(v)} /км`,
      reverse: true,
    }));
}

export function buildPaceGroups(data: DynamicsPoint[]): PaceGroup[] {
  const sorted = [...data].sort((a, b) => a.date.localeCompare(b.date));
  const tri = sorted.filter(isTri);
  const run = sorted.filter((p) => !isTri(p));
  const groups: PaceGroup[] = [];
  if (tri.length) groups.push({ id: 'tri', label: 'Триатлон', series: triSeries(tri) });
  if (run.length) groups.push({ id: 'run', label: 'Бег', series: runSeries(run) });
  return groups;
}

export const hasValues = (s: PaceSeries) => s.points.some((p) => s.value(p) != null);

export function buildInlineSeries(data: DynamicsPoint[]): { options: PaceSeries[]; initial: string } {
  const sorted = [...data].sort((a, b) => a.date.localeCompare(b.date));
  const tri = sorted.filter(isTri);
  const run = sorted.filter((p) => !isTri(p));
  const options = tri.length ? triSeries(tri).filter(hasValues) : [];
  const races: PaceSeries = {
    id: 'races',
    label: options.length ? 'Забеги' : 'Бег',
    valueLabel: 'Темп',
    axisTitle: 'Темп, мин/км',
    points: run,
    value: (p) => positive(p.pace_s_per_km),
    tick: paceMs,
    format: (v) => `${paceMs(v)} /км`,
    reverse: true,
  };
  if (hasValues(races)) options.push(races);
  const triRun = options.find((s) => s.id === 'run');
  const initial = (hasValues(races) && run.length >= tri.length ? races : (triRun ?? options[0]))?.id ?? '';
  return { options, initial };
}
