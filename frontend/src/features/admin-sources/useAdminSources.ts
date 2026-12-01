import type { AdminSourceUpdate } from '@/shared/api';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { adminSourcesApi } from './api';

const key = ['admin', 'sources'] as const;

export function useAdminSources() {
  return useQuery({ queryKey: key, queryFn: ({ signal }) => adminSourcesApi.list(signal) });
}

export function useUpdateSource() {
  const cache = useQueryClient();
  return useMutation({
    mutationFn: ({ id, body }: { id: number; body: AdminSourceUpdate }) => adminSourcesApi.update(id, body),
    onSuccess: () => cache.invalidateQueries({ queryKey: key }),
  });
}
