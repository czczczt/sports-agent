import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { expect, it } from 'vitest';
import { API, renderAs } from '../../../tests/renderAs';
import { server } from '../../../tests/server';
import { LinkModeration } from './LinkModeration';

const proposal = {
  id: 7,
  result_id: 70,
  sport: 'run',
  status: 'pending',
  created_at: null,
  row: {
    full_name_raw: 'Иванов Иван',
    gender: 'M',
    birth_year: 1985,
    city: 'Москва',
    club_raw: 'Сбер',
    place: 3,
    time_s: 1500,
    event_title: 'Забег',
    event_date: '2026-10-01',
    race_name: '10 км',
    source_url: 'https://example.test/p',
  },
  candidates: [
    {
      athlete_id: 11,
      display_name: 'Иванов Иван',
      birth_year: 1985,
      score: 0.82,
      breakdown: { surname: 1, first_name: 1, birth: 0.5 },
    },
  ],
};

it('показывает кандидата с разбивкой и отправляет подтверждение', async () => {
  const decisions: unknown[] = [];
  server.use(
    http.get(`${API}/api/admin/link-moderation`, () => HttpResponse.json([proposal])),
    http.post(`${API}/api/admin/link-moderation/7/decision`, async ({ request }) => {
      decisions.push(await request.json());
      return HttpResponse.json({ id: 7, status: 'resolved', athlete_id: 11 });
    }),
  );
  renderAs('admin', <LinkModeration />);
  expect(await screen.findByText('82%')).toBeTruthy();
  expect(screen.getByText(/Год рождения: 50%/)).toBeTruthy();
  await userEvent.click(screen.getByRole('button', { name: 'Это он' }));
  await waitFor(() => expect(decisions).toEqual([{ action: 'confirm', athlete_id: 11 }]));
});

it('групповое действие отправляет выбранные строки', async () => {
  const bodies: unknown[] = [];
  server.use(
    http.get(`${API}/api/admin/link-moderation`, () => HttpResponse.json([proposal])),
    http.post(`${API}/api/admin/link-moderation/decisions`, async ({ request }) => {
      bodies.push(await request.json());
      return HttpResponse.json({ applied: [{ id: 7, status: 'rejected' }], skipped: [] });
    }),
  );
  renderAs('admin', <LinkModeration />);
  await userEvent.click(await screen.findByRole('checkbox'));
  await userEvent.click(screen.getByRole('button', { name: /Отклонить \(1\)/ }));
  await waitFor(() => expect(bodies).toEqual([{ ids: [7], action: 'reject' }]));
});
