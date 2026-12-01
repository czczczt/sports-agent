import type { AdminSettingItem, AdminSettingKey } from '@/shared/api';

const KNOWN_KEYS: readonly AdminSettingKey[] = [
  'top_n_verify',
  'match_threshold',
  'match_review_threshold',
  'raw_ttl_days',
  'match_window_days',
  'rating_period',
];

export const choiceLabels: Record<string, string> = {
  rolling: 'Скользящий год',
  calendar_year: 'Календарный год',
  ski_season: 'Лыжный сезон',
};

export function editableKey(item: AdminSettingItem): AdminSettingKey | null {
  if (!item.value_type) return null;
  return KNOWN_KEYS.find((key) => key === item.key) ?? null;
}

export function validateNumber(item: AdminSettingItem, raw: string): string | null {
  const value = Number(raw);
  if (raw.trim() === '' || Number.isNaN(value)) return 'Введите число';
  if (item.value_type === 'integer' && !Number.isInteger(value)) return 'Нужно целое число';
  if (item.minimum != null && value < item.minimum) return `Значение не меньше ${item.minimum}`;
  if (item.maximum != null && value > item.maximum) return `Значение не больше ${item.maximum}`;
  return null;
}
