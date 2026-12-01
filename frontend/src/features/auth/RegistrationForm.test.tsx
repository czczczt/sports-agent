import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { expect, it } from 'vitest';
import { API, renderAs } from '../../../tests/renderAs';
import { server } from '../../../tests/server';
import { RegistrationForm } from './RegistrationForm';

async function fillAndSubmit(password: string) {
  renderAs(null, <RegistrationForm switchMode={() => undefined} />);
  await userEvent.type(await screen.findByLabelText(/Фамилия/), 'Иванов');
  await userEvent.type(screen.getByLabelText(/Имя/), 'Иван');
  await userEvent.type(screen.getByLabelText(/Логин/), 'ivanov');
  await userEvent.type(screen.getByLabelText(/Email/), 'i@example.com');
  await userEvent.type(screen.getByLabelText(/Пароль/), password);
  await userEvent.click(screen.getByRole('checkbox'));
  await userEvent.click(screen.getByRole('button', { name: 'Подать заявку' }));
}

it('пароль короче 10 символов отклоняется с русской ошибкой и не уходит на сервер', async () => {
  let called = false;
  server.use(
    http.post(`${API}/api/auth/register`, () => {
      called = true;
      return HttpResponse.json({ message: 'ok' });
    }),
  );
  await fillAndSubmit('123456789');
  expect((await screen.findByRole('alert')).textContent).toBe('Пароль должен содержать не менее 10 символов');
  expect(called).toBe(false);
});

it('пароль из 10 символов принимается', async () => {
  let called = false;
  server.use(
    http.post(`${API}/api/auth/register`, () => {
      called = true;
      return HttpResponse.json({ message: 'Заявка принята' });
    }),
  );
  await fillAndSubmit('1234567890');
  await waitFor(() => expect(called).toBe(true));
});
