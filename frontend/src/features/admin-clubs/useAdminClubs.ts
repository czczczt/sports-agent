import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { adminClubsApi, type ClubPatternCreate } from './api';

const root = ['admin', 'club-patterns'] as const;
const patternsKey = [...root, 'list'] as const;
const reportKey = [...root, 'report'] as const;
const rerunKey = [...root, 'rerun'] as const;

export function useClubPatterns() {
  return useQuery({ queryKey: patternsKey, queryFn: ({ signal }) => adminClubsApi.patterns(signal) });
}

export function useClubReport() {
  return useQuery({ queryKey: reportKey, queryFn: ({ signal }) => adminClubsApi.report(signal) });
}

export function useRerunStatus() {
  return useQuery({
    queryKey: rerunKey,
    queryFn: ({ signal }) => adminClubsApi.rerunStatus(signal),
    refetchInterval: (query) => {
      const status = query.state.data?.job_status;
      return status === 'todo' || status === 'doing' ? 3000 : false;
    },
  });
}

export function useAddPattern() {
  const cache = useQueryClient();
  return useMutation({
    mutationFn: (body: ClubPatternCreate) => adminClubsApi.add(body),
    onSuccess: () => cache.invalidateQueries({ queryKey: root }),
  });
}

export function useRemovePattern() {
  const cache = useQueryClient();
  return useMutation({
    mutationFn: (id: number) => adminClubsApi.remove(id),
    onSuccess: () => cache.invalidateQueries({ queryKey: root }),
  });
}

export function useRerun() {
  const cache = useQueryClient();
  return useMutation({
    mutationFn: () => adminClubsApi.rerun(),
    onSuccess: () => cache.invalidateQueries({ queryKey: rerunKey }),
  });
}
