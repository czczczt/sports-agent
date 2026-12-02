import { render, screen } from '@testing-library/react';
import { createMemoryRouter, RouterProvider, useLocation } from 'react-router-dom';
import { expect, it } from 'vitest';

import { routes } from './router';

function Probe() {
  const { pathname, search } = useLocation();
  return <div data-testid="loc">{pathname + search}</div>;
}

const legacyOnly = (routes[0]?.children ?? []).filter((r) => /-view|rating-formula/.test(r.path ?? ''));

it.each([
  ['/athletes-view/42?x=1', '/athletes/42?x=1'],
  ['/rating-view?sport=ski', '/rating?sport=ski'],
  ['/rating-formula?sport=run', '/rating/formula?sport=run'],
  ['/events-view/7', '/events/7'],
  ['/races-view/5?athlete_id=9', '/races/5?athlete_id=9'],
])('старый %s ведёт на %s', async (from, to) => {
  const router = createMemoryRouter([...legacyOnly, { path: '*', element: <Probe /> }], {
    initialEntries: [from],
  });
  render(<RouterProvider router={router} />);
  await screen.findByTestId('loc');
  expect(screen.getByTestId('loc').textContent).toBe(to);
});
