import type { AdminUserCreate, AdminUserUpdate } from '@/shared/api';
import { client, responseData } from '@/shared/api';

export interface UserFilters {
  role: string;
  status: string;
}

export const adminUsersApi = {
  list: (filters: UserFilters, signal?: AbortSignal) =>
    responseData(
      client.GET('/api/admin/users', {
        params: {
          query: { role: filters.role || undefined, status: filters.status || undefined, limit: 200 },
        },
        signal,
      }),
    ),
  create: (body: AdminUserCreate) => responseData(client.POST('/api/admin/users', { body })),
  update: (userId: number, body: AdminUserUpdate) =>
    responseData(client.PATCH('/api/admin/users/{user_id}', { params: { path: { user_id: userId } }, body })),
};
