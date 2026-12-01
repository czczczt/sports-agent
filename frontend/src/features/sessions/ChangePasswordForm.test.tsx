import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { expect, it } from 'vitest';
import { API, renderAs } from '../../../tests/renderAs';
import { server } from '../../../tests/server';
import { ChangePasswordForm } from './ChangePasswordForm';

async function fill(current: string, next: string, confirm: string) {
  renderAs('user', <ChangePasswordForm />);
  await userEvent.type(await screen.findByLabelText('Текущий пароль'), current);
  await userEvent.type(screen.getByLabelText(/^Новый пароль/), next);
  await userEvent.type(screen.getByLabelText('Повторите новый пароль'), confirm);
  await userEvent.click(screen.getByRole('button', { name: 'Сменить пароль' }));
}

it('успех: отправляет пароли, показывает сообщение про остальные сессии и очищает поля', async () => {
  let body: unknown;
  server.use(
    http.post(`${API}/api/auth/change-password`, async ({ request }) => {
      body = await request.json();
      return new HttpResponse(null, { status: 204 });
    }),
  );
  await fill('old-password-1', 'new-password-1', 'new-password-1');
  expect((await screen.findByRole('status')).textContent).toContain('Остальные сессии завершены');
  expect(body).toEqual({ current_password: 'old-password-1', new_password: 'new-password-1' });
  expect((screen.getByLabelText('Текущий пароль') as HTMLInputElement).value).toBe('');
  expect((screen.getByLabelText(/^Новый пароль/) as HTMLInputElement).value).toBe('');
});

it('неверный текущий пароль (400): показывает detail сервера', async () => {
  server.use(
    http.post(`${API}/api/auth/change-password`, () =>
      HttpResponse.json({ detail: 'Неверный текущий пароль' }, { status: 400 }),
    ),
  );
  await fill('wrong-password', 'new-password-1', 'new-password-1');
  expect((await screen.findByRole('alert')).textContent).toBe('Неверный текущий пароль');
});

it('422: общее сообщение о валидации', async () => {
  server.use(
    http.post(`${API}/api/auth/change-password`, () =>
      HttpResponse.json({ detail: [{ loc: ['body', 'new_password'], msg: 'too weak' }] }, { status: 422 }),
    ),
  );
  await fill('old-password-1', 'new-password-1', 'new-password-1');
  expect((await screen.findByRole('alert')).textContent).toBe('Проверьте введённые данные');
});

it('несовпадение подтверждения не уходит на сервер', async () => {
  let called = false;
  server.use(
    http.post(`${API}/api/auth/change-password`, () => {
      called = true;
      return new HttpResponse(null, { status: 204 });
    }),
  );
  await fill('old-password-1', 'new-password-1', 'new-password-2');
  expect((await screen.findByRole('alert')).textContent).toBe('Пароли не совпадают');
  expect(called).toBe(false);
});

it('короткий новый пароль отклоняется с русской ошибкой', async () => {
  let called = false;
  server.use(
    http.post(`${API}/api/auth/change-password`, () => {
      called = true;
      return new HttpResponse(null, { status: 204 });
    }),
  );
  await fill('old-password-1', '123456789', '123456789');
  expect((await screen.findByRole('alert')).textContent).toBe('Пароль должен содержать не менее 10 символов');
  await waitFor(() => expect(called).toBe(false));
});
