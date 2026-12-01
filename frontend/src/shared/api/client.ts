import createClient from 'openapi-fetch';
import { z } from 'zod';
import type { paths } from './schema';

export class ApiError extends Error {
  constructor(
    public status: number,
    public detail: string,
    public retryAfter: number | null = null,
  ) {
    super(detail);
    this.name = 'ApiError';
  }
}

const validationIssue = z.object({ loc: z.array(z.union([z.string(), z.number()])), msg: z.string() });
const errorBody = z.object({ detail: z.union([z.string(), z.array(validationIssue)]) });
const SESSION_PATHS = ['/api/auth/login', '/api/auth/me', '/api/auth/logout'];

let unauthorizedHandler: (() => void) | null = null;

export function setUnauthorizedHandler(handler: (() => void) | null): void {
  unauthorizedHandler = handler;
}

export function readCookie(name: string): string | null {
  const prefix = name + '=';
  for (const part of document.cookie.split(';')) {
    const trimmed = part.trim();
    if (trimmed.startsWith(prefix)) {
      return decodeURIComponent(trimmed.slice(prefix.length));
    }
  }
  return null;
}

export const client = createClient<paths>({
  baseUrl: import.meta.env.VITE_API_URL || window.location.origin,
  credentials: 'same-origin',
  querySerializer(params) {
    const search = new URLSearchParams();
    for (const [key, value] of Object.entries(params)) {
      if (value != null && value !== '') search.set(key, String(value));
    }
    return search.toString();
  },
});

client.use({
  onRequest({ request }) {
    if (!['GET', 'HEAD', 'OPTIONS'].includes(request.method.toUpperCase())) {
      const csrf = readCookie('csrf_token');
      if (csrf) request.headers.set('X-CSRF-Token', csrf);
    }
    request.headers.set('Accept', 'application/json');
    return request;
  },
  async onResponse({ response }) {
    if (response.ok) return response;
    if (response.status === 401 && !SESSION_PATHS.includes(new URL(response.url).pathname)) {
      unauthorizedHandler?.();
    }
    const payload: unknown = await response.json().catch(() => null);
    const parsed = errorBody.safeParse(payload);
    const detail = parsed.success ? parsed.data.detail : response.statusText;
    const message =
      typeof detail === 'string'
        ? detail
        : detail
            .map((issue) =>
              [issue.loc.filter((part) => part !== 'body').join('.'), issue.msg].filter(Boolean).join(': '),
            )
            .join(', ');
    const retryAfter = Number(response.headers.get('Retry-After'));
    throw new ApiError(
      response.status,
      message || 'Ошибка ' + response.status,
      Number.isFinite(retryAfter) && retryAfter > 0 ? retryAfter : null,
    );
  },
});

export function authErrorMessage(err: unknown, fallback: string): string {
  if (err instanceof ApiError) {
    if (err.status === 429) {
      const wait = err.retryAfter ? ` Повторите через ${err.retryAfter} с.` : '';
      return `${err.detail}${wait}`;
    }
    if (err.status === 403 && err.detail.includes('Origin')) {
      return 'Запрос отклонён: недопустимый источник (Origin). Откройте сайт по основному адресу и повторите.';
    }
    return err.detail;
  }
  return err instanceof Error ? err.message : fallback;
}

export async function responseData<T>(request: Promise<{ data?: T; response: Response }>): Promise<T> {
  const { data, response } = await request;
  if (data === undefined) throw new ApiError(response.status, 'Пустой ответ сервера');
  return data;
}

export interface Page<T> {
  items: T[];
  total: number;
}

export async function pagedData<T>(
  request: Promise<{ data?: T[]; response: Response }>,
  offset: number,
): Promise<Page<T>> {
  const { data, response } = await request;
  if (data === undefined) throw new ApiError(response.status, 'Пустой ответ сервера');
  const header = response.headers.get('X-Total-Count');
  const total = header === null || header === '' ? Number.NaN : Number(header);
  return { items: data, total: Number.isFinite(total) ? total : offset + data.length };
}
