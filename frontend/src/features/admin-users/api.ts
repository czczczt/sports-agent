import type { AdminUserCreate, AdminUserUpdate } from '@/shared/api';
import { client, pagedData, responseData } from '@/shared/api';

export const USERS_PAGE_SIZE = 50;

export interface UserFilters {
  role: string;
  status: string;
  offset: number;
}

export const adminUsersApi = {
  list: (filters: UserFilters, signal?: AbortSignal) =>
    pagedData(
      client.GET('/api/admin/users', {
        params: {
          query: {
            role: filters.role || undefined,
            status: filters.status || undefined,
            limit: USERS_PAGE_SIZE,
            offset: filters.offset,
          },
        },
        signal,
      }),
      filters.offset,
    ),
  create: (body: AdminUserCreate) => responseData(client.POST('/api/admin/users', { body })),
  update: (userId: number, body: AdminUserUpdate) =>
    responseData(client.PATCH('/api/admin/users/{user_id}', { params: { path: { user_id: userId } }, body })),
};
