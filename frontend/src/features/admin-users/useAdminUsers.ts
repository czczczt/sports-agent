import type { AdminUserCreate, AdminUserUpdate } from '@/shared/api';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { adminUsersApi, type UserFilters } from './api';

export function useAdminUsers(filters: UserFilters) {
  return useQuery({
    queryKey: ['admin', 'users', filters],
    queryFn: ({ signal }) => adminUsersApi.list(filters, signal),
    placeholderData: (previous) => previous,
  });
}

export function useUpdateUser() {
  const cache = useQueryClient();
  return useMutation({
    mutationFn: ({ id, body }: { id: number; body: AdminUserUpdate }) => adminUsersApi.update(id, body),
    onSuccess: () => cache.invalidateQueries({ queryKey: ['admin', 'users'] }),
  });
}

export function useCreateUser() {
  const cache = useQueryClient();
  return useMutation({
    mutationFn: (body: AdminUserCreate) => adminUsersApi.create(body),
    onSuccess: () => cache.invalidateQueries({ queryKey: ['admin', 'users'] }),
  });
}
