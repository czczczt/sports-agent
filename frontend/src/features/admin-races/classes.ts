import type { DistanceClass } from '@/shared/api';

interface ClassOption {
  value: DistanceClass;
  label: string;
}

const RUN: ClassOption[] = [
  { value: '60m', label: '60 м' },
  { value: '100m', label: '100 м' },
  { value: '200m', label: '200 м' },
  { value: '400m', label: '400 м' },
  { value: '800m', label: '800 м' },
  { value: '1000m', label: '1000 м' },
  { value: '1500m', label: '1500 м' },
  { value: '1mile', label: '1 миля' },
  { value: '3000m', label: '3000 м' },
  { value: '5000m', label: '5000 м' },
  { value: '10000m', label: '10 000 м' },
  { value: 'half_marathon', label: 'Полумарафон' },
  { value: 'marathon', label: 'Марафон' },
  { value: '100km', label: '100 км' },
  { value: '24h', label: '24 часа' },
];

const TRIATHLON: ClassOption[] = [
  { value: 'full', label: 'Полное железное расстояние' },
  { value: 'half', label: 'Половинная дистанция' },
  { value: 'olympic', label: 'Олимпийская дистанция' },
  { value: 'sprint', label: 'Спринт' },
  { value: 'supersprint', label: 'Суперспринт' },
  { value: 'indoor', label: 'Индор' },
];

export const KEEP = '';
export const CLEAR = '__clear__';

export function classOptionsFor(sport: string | null | undefined): ClassOption[] {
  if (sport === 'run') return RUN;
  if (sport === 'triathlon') return TRIATHLON;
  if (!sport) return [...RUN, ...TRIATHLON];
  return [];
}

export function classChoices(sport: string | null | undefined) {
  return [
    { value: KEEP, label: 'Не менять' },
    { value: CLEAR, label: 'Не задан (снять)' },
    ...classOptionsFor(sport),
  ];
}

export function classPayload(
  choice: string,
  sport: string | null | undefined,
): DistanceClass | null | undefined {
  if (choice === KEEP) return undefined;
  if (choice === CLEAR) return null;
  return classOptionsFor(sport).find((option) => option.value === choice)?.value;
}
