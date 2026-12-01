import type { ManualProtocolRow } from '@/shared/api';

export interface ParsedProtocol {
  rows: ManualProtocolRow[];
  errors: string[];
}

const STATUSES = ['FIN', 'DNF', 'DSQ', 'DNS'];

export function parseTime(value: string): number | null {
  const parts = value.trim().replace(',', '.').split(':');
  if (parts.length > 3 || parts.some((part) => part === '' || Number.isNaN(Number(part)))) return null;
  return parts.reduce((total, part) => total * 60 + Number(part), 0);
}

export function parseProtocol(text: string): ParsedProtocol {
  const rows: ManualProtocolRow[] = [];
  const errors: string[] = [];
  text.split(/\r?\n/).forEach((line, index) => {
    if (!line.trim()) return;
    const [name = '', gender = '', year = '', club = '', status = '', place = '', time = ''] = line
      .split(/\t|;/)
      .map((cell) => cell.trim());
    const fail = (reason: string) => errors.push(`Строка ${index + 1}: ${reason}`);
    const state = (status || 'FIN').toUpperCase();
    const seconds = time ? parseTime(time) : null;
    if (!name) return fail('не указано ФИО');
    if (gender && !['M', 'F'].includes(gender.toUpperCase())) return fail('пол должен быть M или F');
    if (year && !/^\d{4}$/.test(year)) return fail('год рождения должен состоять из 4 цифр');
    if (!STATUSES.includes(state)) return fail(`статус должен быть одним из ${STATUSES.join(', ')}`);
    if (place && !/^\d+$/.test(place)) return fail('место должно быть числом');
    if (time && seconds === null) return fail('время должно быть в формате ч:мм:сс');
    if (state === 'FIN' && seconds === null) return fail('для финишёра нужно время');
    rows.push({
      full_name_raw: name,
      gender: gender ? gender.toUpperCase() : null,
      birth_year: year ? Number(year) : null,
      club_raw: club || null,
      status: state,
      place_abs: place ? Number(place) : null,
      chip_time_s: seconds,
    });
  });
  return { rows, errors };
}
