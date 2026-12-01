import { screen } from '@testing-library/react';
import { http, HttpResponse } from 'msw';
import { expect, it } from 'vitest';
import { API, renderAs } from '../../../tests/renderAs';
import { server } from '../../../tests/server';
import { AdminSummaryView } from './AdminSummaryView';

const summary = {
  pending_access_requests_count: 3,
  pending_reports_count: 2,
  unverified_top_n_count: 5,
  trails_without_elevation_count: 1,
  failed_adapters_count: 0,
  captain_not_employee_changes: [
    {
      audit_id: 1,
      athlete_id: 42,
      athlete_name: 'иванов иван',
      moderator_username: 'cap1',
      old_status: 'presumed',
      new_status: 'not_employee',
      created_at: '2026-11-20T10:00:00Z',
      comment: null,
    },
  ],
};

it('админ видит счётчики очередей и журнал с переходами', async () => {
  server.use(http.get(`${API}/api/admin/summary`, () => HttpResponse.json(summary)));
  renderAs('admin', <AdminSummaryView />);
  const tile = (await screen.findByText('Заявки на доступ')).closest('a');
  expect(tile?.getAttribute('href')).toBe('/admin/requests?tab=access');
  expect(tile?.textContent).toContain('3');
  expect(screen.getByText('Не проверены в топе').closest('a')?.textContent).toContain('5');
  expect(screen.getByRole('link', { name: 'Иванов Иван' }).getAttribute('href')).toBe(
    '/admin/athletes?athlete_id=42',
  );
  expect(screen.getByText('cap1')).toBeTruthy();
});

it('капитан не видит сводку и не отправляет запрос', async () => {
  renderAs('captain', <AdminSummaryView />);
  expect(await screen.findByText('Требуются права администратора')).toBeTruthy();
});

it('пользователь не видит сводку', async () => {
  renderAs('user', <AdminSummaryView />);
  expect(await screen.findByText('Требуются права администратора')).toBeTruthy();
});
