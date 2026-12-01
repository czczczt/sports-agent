import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { sessionsApi } from './api';

const key = ['sessions'] as const;

export function useSessions() {
  return useQuery({ queryKey: key, queryFn: ({ signal }) => sessionsApi.list(signal) });
}

export function useRevokeSession() {
  const cache = useQueryClient();
  return useMutation({
    mutationFn: sessionsApi.revoke,
    onSettled: () => cache.invalidateQueries({ queryKey: key }),
  });
}

export function useRevokeOthers() {
  const cache = useQueryClient();
  return useMutation({
    mutationFn: sessionsApi.revokeOthers,
    onSettled: () => cache.invalidateQueries({ queryKey: key }),
  });
}
