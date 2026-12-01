import { http, HttpResponse } from 'msw';
import { setupServer } from 'msw/node';

export const server = setupServer(
  http.get('http://localhost:5173/api/admin/access-requests/pending-count', () =>
    HttpResponse.json({ pending: 0 }),
  ),
);
