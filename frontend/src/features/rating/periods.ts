export interface PeriodOption {
  value: string;
  label: string;
}

export function archiveOptions(sport: string, now: Date = new Date()): PeriodOption[] {
  if (sport === 'ski') {
    const start = now.getMonth() >= 10 ? now.getFullYear() : now.getFullYear() - 1;
    return [0, 1, 2].map((shift) => {
      const year = start - shift;
      const tail = String((year + 1) % 100).padStart(2, '0');
      return { value: `ski_${year}_${tail}`, label: `Сезон ${year}/${tail}` };
    });
  }
  return [0, 1, 2, 3].map((shift) => {
    const year = now.getFullYear() - shift;
    return { value: String(year), label: `${year} год` };
  });
}

export function normalizePeriod(sport: string, period: string | null): string | null {
  if (!period) return null;
  return archiveOptions(sport).some((option) => option.value === period) ? period : null;
}

export function presetLabel(sport: string): string {
  return sport === 'ski' ? 'Сезон' : 'Календарный год';
}

export function periodCaption(sport: string, period: string | null): string {
  if (!period) return 'Последние 365 дней';
  return archiveOptions(sport).find((o) => o.value === period)?.label ?? 'Период';
}
