import { screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { expect, it } from 'vitest';
import { API, renderAs } from '../../../tests/renderAs';
import { server } from '../../../tests/server';
import { LoginForm } from './LoginForm';

async function submitLogin(response: () => Response) {
  server.use(http.post(`${API}/api/auth/login`, response));
  renderAs(null, <LoginForm switchMode={() => undefined} />);
  await userEvent.type(await screen.findByLabelText('Логин или Email'), 'user');
  await userEvent.type(screen.getByLabelText('Пароль'), 'secret');
  await userEvent.click(screen.getByRole('button', { name: 'Войти' }));
  return screen.findByRole('alert');
}

it('429 показывает detail сервера и Retry-After', async () => {
  const alert = await submitLogin(() =>
    HttpResponse.json(
      { detail: 'Слишком много попыток входа.' },
      { status: 429, headers: { 'Retry-After': '42' } },
    ),
  );
  expect(alert.textContent).toBe('Слишком много попыток входа. Повторите через 42 с.');
});

it('429 без Retry-After показывает только detail', async () => {
  const alert = await submitLogin(() =>
    HttpResponse.json({ detail: 'Слишком много попыток входа.' }, { status: 429 }),
  );
  expect(alert.textContent).toBe('Слишком много попыток входа.');
});

it('403 с Origin даёт понятное сообщение', async () => {
  const alert = await submitLogin(() =>
    HttpResponse.json({ detail: 'Недопустимый источник запроса (Origin)' }, { status: 403 }),
  );
  expect(alert.textContent).toContain('недопустимый источник');
});
