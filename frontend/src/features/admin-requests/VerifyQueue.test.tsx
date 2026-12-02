import { screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { expect, it } from 'vitest';
import { API, renderAs } from '../../../tests/renderAs';
import { server } from '../../../tests/server';
import { VerifyQueue } from './VerifyQueue';

const item = {
  athlete_id: 7,
  display_name: 'Старый Иван',
  gender: 'M',
  birth_year: 1970,
  sport: 'run',
  rank: 0,
  points: 0,
  starts_count: 1,
  employee_status: 'presumed',
  linked_user_id: null,
  linked_username: null,
  linked_user_email: null,
};

it('показывает причину «Клуб исключён из шаблонов» только у помеченных спортсменов', async () => {
  server.use(
    http.get(`${API}/api/admin/verify-queue`, () =>
      HttpResponse.json([
        { ...item, review_reason: 'club_pattern_excluded' },
        { ...item, athlete_id: 8, display_name: 'Обычный Пётр', review_reason: null },
      ]),
    ),
  );
  renderAs('captain', <VerifyQueue />, { sports: ['run'] });
  expect(await screen.findByText('Клуб исключён из шаблонов')).toBeTruthy();
  expect(screen.getAllByText('Не проверен')).toHaveLength(2);
  expect(screen.getAllByText('Клуб исключён из шаблонов')).toHaveLength(1);
});

it('поле примечания раскрывается по кнопке-иконке', async () => {
  server.use(http.get(`${API}/api/admin/verify-queue`, () => HttpResponse.json([item])));
  renderAs('captain', <VerifyQueue />, { sports: ['run'] });
  const toggle = await screen.findByRole('button', { name: 'Примечание проверки в «Пульсе»' });
  expect(screen.queryByRole('textbox')).toBeNull();
  await userEvent.click(toggle);
  expect(screen.getByRole('textbox', { name: 'Примечание проверки в «Пульсе»' })).toBeTruthy();
});
