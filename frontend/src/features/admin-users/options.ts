export const roleOptions = [
  { value: 'user', label: 'Пользователь' },
  { value: 'captain', label: 'Капитан' },
  { value: 'admin', label: 'Администратор' },
] as const;

export const statusOptions = [
  { value: 'pending', label: 'Ожидает' },
  { value: 'active', label: 'Активен' },
  { value: 'rejected', label: 'Отклонён' },
  { value: 'blocked', label: 'Заблокирован' },
] as const;

export const userSports = ['run', 'ski', 'biathlon', 'triathlon', 'trail'] as const;

export const createStatusOptions = statusOptions.filter(
  (option) => option.value === 'active' || option.value === 'blocked',
);

export const labelOf = (options: readonly { value: string; label: string }[], value: string) =>
  options.find((option) => option.value === value)?.label ?? value;
