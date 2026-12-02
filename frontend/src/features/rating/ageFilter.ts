export const AGE_MAX = 120;

export function parseAge(raw: string): number | null {
  const text = raw.trim();
  if (!/^\d{1,3}$/.test(text)) return null;
  const value = Number(text);
  return value <= AGE_MAX ? value : null;
}

export interface AgeErrors {
  from: string | null;
  to: string | null;
}

export function ageErrors(from: string, to: string): AgeErrors {
  const fieldError = (raw: string) =>
    raw.trim() !== '' && parseAge(raw) === null ? `Целое число от 0 до ${AGE_MAX}` : null;
  const errors = { from: fieldError(from), to: fieldError(to) };
  const a = parseAge(from);
  const b = parseAge(to);
  if (!errors.from && !errors.to && a !== null && b !== null && a > b) {
    return { from: 'Не больше значения «до»', to: null };
  }
  return errors;
}

export function ageIsValid(from: string, to: string): boolean {
  const errors = ageErrors(from, to);
  return !errors.from && !errors.to;
}
