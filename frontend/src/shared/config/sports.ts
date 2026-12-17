export const TRAIL_ELEVATION = {
  missing: 'Набор высоты (D+) не подтверждён. Баллы пока не начислены.',
  zero: 'D+ 0 м. Для начисления баллов нужен положительный набор.',
};

export const RATING_SPORTS = [
  { id: 'run', label: 'Бег' },
  { id: 'ski', label: 'Лыжи' },
  { id: 'triathlon', label: 'Триатлон' },
  { id: 'trail', label: 'Трейл' },
] as const;

export type RatingSport = (typeof RATING_SPORTS)[number]['id'];

export function parseRatingSport(value: string | null | undefined): RatingSport | null {
  const id = value?.toLowerCase();
  return RATING_SPORTS.find((s) => s.id === id)?.id ?? null;
}

export function ratingSportLabel(sport: string): string {
  return RATING_SPORTS.find((s) => s.id === sport)?.label ?? sport;
}

export const SPORT_FORMULA_HINTS: Record<RatingSport, string> = {
  run: 'Нормативы по году, дистанции и полу',
  ski: 'Σ баллы за место + очки RL ÷ 7',
  triathlon: 'Относительно лидера возрастной группы',
  trail: 'Относительно лидера, км и набор высоты',
};

export const SPORT_FORMULA_LINKS: Record<RatingSport, string> = {
  run: 'Как считается беговой рейтинг',
  ski: 'Как считается лыжный рейтинг',
  triathlon: 'Как считается рейтинг триатлона',
  trail: 'Как считается рейтинг трейла',
};

export const TRIATHLON_CLASSES = [
  { value: 'full', label: 'Полное железное расстояние', distance: '226 км', rmax: 10000 },
  { value: 'half', label: 'Половинная дистанция', distance: '113 км', rmax: 5000 },
  { value: 'olympic', label: 'Олимпийская дистанция', distance: '51,5 км', rmax: 2500 },
  { value: 'sprint', label: 'Спринт', distance: '25,75 км', rmax: 1250 },
  { value: 'supersprint', label: 'Суперспринт', distance: null, rmax: 625 },
  { value: 'indoor', label: 'Индор', distance: null, rmax: 625 },
] as const;

export const TRIATHLON_STARTS = [
  { value: 'regular', label: 'Обычный', k: 1 },
  { value: 'worlds', label: 'Чемпионат мира', k: 1.1 },
  { value: 'kona', label: 'Kona', k: 1.15 },
] as const;

export const TRIATHLON_SPLITS = [
  { code: 'swim', label: 'Плавание' },
  { code: 't1', label: 'T1' },
  { code: 'bike', label: 'Вело' },
  { code: 't2', label: 'T2' },
  { code: 'run', label: 'Бег' },
] as const;

export const TEAM_TYPES: Record<string, string> = { M: 'Мужская', F: 'Женская', mix: 'Смешанная' };

export function relayTeamType(gender: string | null | undefined): string {
  const key = gender === 'M' || gender === 'F' ? gender : 'mix';
  return TEAM_TYPES[key] as string;
}
