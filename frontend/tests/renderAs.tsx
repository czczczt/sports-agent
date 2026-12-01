import { AuthProvider } from '@/shared/session';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { vi } from 'vitest';
import type { ReactNode } from 'react';
import { MemoryRouter } from 'react-router-dom';
import { server } from './server';

export const API = 'http://localhost:5173';

export type Role = 'admin' | 'captain' | 'user';

export function renderAs(
  role: Role | null,
  ui: ReactNode,
  options: { route?: string; sports?: string[] } = {},
) {
  server.use(
    http.get(`${API}/api/auth/me`, () =>
      role === null
        ? HttpResponse.json({ detail: 'Not authenticated' }, { status: 401 })
        : HttpResponse.json({
            id: 1,
            username: role,
            role,
            status: 'active',
            display_name: role,
            athlete_id: null,
            captain_sports: options.sports ?? [],
          }),
    ),
  );
  const cache = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={cache}>
      <AuthProvider>
        <MemoryRouter initialEntries={[options.route ?? '/']}>{ui}</MemoryRouter>
      </AuthProvider>
    </QueryClientProvider>,
  );
}

export async function choose(select: HTMLElement, label: string) {
  select.focus();
  await userEvent.keyboard(label);
}

export function mockLayout() {
  vi.spyOn(Element.prototype, 'getBoundingClientRect').mockReturnValue(new DOMRect(0, 100, 200, 40));
  Object.defineProperty(document.documentElement, 'clientHeight', { value: 800, configurable: true });
  Object.defineProperty(document.documentElement, 'clientWidth', { value: 1200, configurable: true });
}
