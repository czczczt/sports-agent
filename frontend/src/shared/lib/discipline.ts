export type DisciplineCode = 'swim' | 't1' | 'bike' | 't2' | 'run';

const DISCIPLINE_VARS: Record<DisciplineCode, string> = {
  swim: '--disc-swim',
  t1: '--disc-transition',
  bike: '--disc-bike',
  t2: '--disc-transition',
  run: '--disc-run',
};

export const DISCIPLINE_LABELS: Record<DisciplineCode, string> = {
  swim: 'Плавание',
  t1: 'T1',
  bike: 'Вело',
  t2: 'T2',
  run: 'Бег',
};

export function disciplineVar(code: DisciplineCode): string {
  return DISCIPLINE_VARS[code];
}

export function disciplineColor(code: DisciplineCode): string {
  return `var(${DISCIPLINE_VARS[code]})`;
}

export interface SportAccent {
  color: string;
  soft: string;
}

export function sportAccent(sport?: string | null): SportAccent {
  switch (sport?.toLowerCase()) {
    case 'triathlon':
      return { color: 'var(--sport-tri)', soft: 'var(--sport-tri-soft)' };
    case 'ski':
    case 'biathlon':
      return { color: 'var(--sport-ski)', soft: 'var(--sport-ski-soft)' };
    case 'trail':
      return { color: 'var(--sport-trail)', soft: 'var(--sport-trail-soft)' };
    default:
      return { color: 'var(--sport-run)', soft: 'var(--sport-run-soft)' };
  }
}
