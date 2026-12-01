import { useQuery } from '@tanstack/react-query';
import { adminApi } from './api';

export const PENDING_COUNT_KEY = ['admin', 'pending-count'] as const;

export function usePendingAccessCount(enabled: boolean): number {
  const query = useQuery({
    queryKey: PENDING_COUNT_KEY,
    queryFn: ({ signal }) => adminApi.pendingCount(signal),
    enabled,
    refetchInterval: 60_000,
    retry: false,
  });
  return enabled && query.data ? query.data.pending : 0;
}
