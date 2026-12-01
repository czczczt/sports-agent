export const employeeStatusOptions = [
  { value: 'presumed', label: 'Предположительно сотрудник' },
  { value: 'confirmed', label: 'Подтверждённый сотрудник' },
  { value: 'not_employee', label: 'Не сотрудник' },
] as const;

export const genderOptions = [
  { value: '', label: 'Не указан' },
  { value: 'M', label: 'Мужской' },
  { value: 'F', label: 'Женский' },
] as const;

export const hiddenOptions = [
  { value: '', label: 'Все' },
  { value: 'false', label: 'Видимые' },
  { value: 'true', label: 'Скрытые' },
] as const;

export const PAGE_SIZE = 50;
