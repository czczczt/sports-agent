import { screen } from '@testing-library/react';
import { http, HttpResponse } from 'msw';
import { expect, it } from 'vitest';
import { API, renderAs } from '../../../tests/renderAs';
import { server } from '../../../tests/server';
import { RatingFormulaView } from './RatingFormulaView';

function show(route: string) {
  server.use(http.get(`${API}/api/rating/formula`, () => HttpResponse.json({ year: 2026, norms: [] })));
  renderAs('user', <RatingFormulaView />, { route });
}

it('вкладка вида спорта открывается из параметра sport', async () => {
  show('/rating/formula?sport=triathlon');
  expect(await screen.findByRole('heading', { name: 'Триатлон' })).toBeTruthy();
  expect(screen.queryByRole('heading', { name: 'Беговой рейтинг' })).toBeNull();
  expect(screen.getByRole('button', { name: 'Триатлон' }).getAttribute('aria-pressed')).toBe('true');
});

it('формула триатлона с max(0, …), статусами старта и эстафетами', async () => {
  show('/rating/formula?sport=triathlon');
  expect(await screen.findByText(/баллы = max\(0, \(Rmax/)).toBeTruthy();
  expect(screen.getByText('1,15')).toBeTruthy();
  expect(screen.getByText(/баллы команды × этапы \/ 3/)).toBeTruthy();
});

it('без параметра показаны все виды', async () => {
  show('/rating/formula');
  expect(await screen.findByRole('heading', { name: 'Беговой рейтинг' })).toBeTruthy();
  expect(screen.getByRole('heading', { name: 'Трейлраннинг' })).toBeTruthy();
});
