export interface CreateUserFields {
  username: string;
  email: string;
  password: string;
  athleteId: string;
}

const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

export function validateCreateUser({
  username,
  email,
  password,
  athleteId,
}: CreateUserFields): string | null {
  if (username.length < 3 || username.length > 100) return 'Логин должен содержать от 3 до 100 символов';
  if (email && !EMAIL.test(email)) return 'Введите корректный email';
  if (password.length < 10 || password.length > 128) return 'Пароль должен содержать от 10 до 128 символов';
  if (athleteId && !/^[1-9]\d*$/.test(athleteId)) return 'ID спортсмена должен быть положительным числом';
  return null;
}
