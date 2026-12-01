import { useQuery } from '@tanstack/react-query';
import { adminSummaryApi } from './api';

export function useAdminSummary(enabled: boolean) {
  return useQuery({
    queryKey: ['admin', 'summary'],
    queryFn: ({ signal }) => adminSummaryApi.summary(signal),
    enabled,
  });
}
