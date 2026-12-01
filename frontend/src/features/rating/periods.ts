export const AGE_GROUPS = ['18-29', '30-39', '40-49', '50-59', '60+'] as const;

export interface PeriodOption {
  value: string;
  label: string;
}

const ROLLING: PeriodOption = { value: '', label: 'Скользящий год' };

export function periodOptions(sport: string, now: Date = new Date()): PeriodOption[] {
  if (sport === 'ski') {
    const start = now.getMonth() >= 10 ? now.getFullYear() : now.getFullYear() - 1;
    const seasons = [0, 1, 2].map((shift) => {
      const year = start - shift;
      const tail = String((year + 1) % 100).padStart(2, '0');
      return { value: `ski_${year}_${tail}`, label: `Сезон ${year}/${tail}` };
    });
    return [ROLLING, ...seasons];
  }
  const years = [0, 1, 2, 3].map((shift) => {
    const year = now.getFullYear() - shift;
    return { value: String(year), label: `${year} год` };
  });
  return [ROLLING, ...years];
}

export function normalizePeriod(sport: string, period: string | null): string | null {
  if (!period) return null;
  return periodOptions(sport).some((option) => option.value === period) ? period : null;
}
