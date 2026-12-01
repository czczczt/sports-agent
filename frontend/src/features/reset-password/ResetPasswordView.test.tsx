import { screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { expect, it } from 'vitest';
import { API, renderAs } from '../../../tests/renderAs';
import { server } from '../../../tests/server';
import { ResetPasswordView } from './ResetPasswordView';

async function fill(password: string) {
  await userEvent.type(await screen.findByLabelText('Новый пароль'), password);
  await userEvent.type(screen.getByLabelText('Повторите пароль'), password);
  await userEvent.click(screen.getByRole('button', { name: 'Установить пароль' }));
}

it('короткий пароль отклоняется на клиенте: минимум 10 символов', async () => {
  let posts = 0;
  server.use(
    http.post(`${API}/api/auth/password-reset`, () => {
      posts += 1;
      return HttpResponse.json({});
    }),
  );
  renderAs('user', <ResetPasswordView />, { route: '/reset-password?token=abc' });
  await fill('123456789');
  expect((await screen.findByRole('alert')).textContent).toContain('не менее 10 символов');
  expect(posts).toBe(0);
});

it('устаревший токен показывает понятное сообщение', async () => {
  server.use(
    http.post(`${API}/api/auth/password-reset`, () =>
      HttpResponse.json({ detail: 'Token expired' }, { status: 400 }),
    ),
  );
  renderAs('user', <ResetPasswordView />, { route: '/reset-password?token=abc' });
  await fill('long-enough-pass');
  expect((await screen.findByRole('alert')).textContent).toContain('устарела или недействительна');
});

it('успешная смена ведёт ко входу', async () => {
  server.use(http.post(`${API}/api/auth/password-reset`, () => HttpResponse.json({})));
  renderAs('user', <ResetPasswordView />, { route: '/reset-password?token=abc' });
  await fill('long-enough-pass');
  expect(await screen.findByRole('button', { name: 'Перейти ко входу' })).toBeTruthy();
});
