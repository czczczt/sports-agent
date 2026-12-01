import type { AdminAthleteCreate, AdminAthleteUpdate } from '@/shared/api';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { adminAthletesApi, type AthleteFilters } from './api';
import { PAGE_SIZE } from './options';

const root = ['admin', 'athletes'] as const;

export function useAdminAthletes(filters: AthleteFilters) {
  return useQuery({
    queryKey: [...root, 'list', filters],
    queryFn: ({ signal }) => adminAthletesApi.list(filters, PAGE_SIZE, signal),
    placeholderData: (previous) => previous,
  });
}

export function useAdminAthlete(athleteId: number | null) {
  return useQuery({
    queryKey: [...root, 'detail', athleteId],
    queryFn: ({ signal }) => adminAthletesApi.detail(athleteId ?? 0, signal),
    enabled: athleteId !== null,
  });
}

export function useCreateAthlete() {
  const cache = useQueryClient();
  return useMutation({
    mutationFn: (body: AdminAthleteCreate) => adminAthletesApi.create(body),
    onSuccess: () => cache.invalidateQueries({ queryKey: root }),
  });
}

export function useUpdateAthlete(athleteId: number) {
  const cache = useQueryClient();
  return useMutation({
    mutationFn: (body: AdminAthleteUpdate) => adminAthletesApi.update(athleteId, body),
    onSuccess: () => cache.invalidateQueries({ queryKey: root }),
  });
}

export function useImportRoster() {
  const cache = useQueryClient();
  return useMutation({
    mutationFn: adminAthletesApi.importRoster,
    onSuccess: () => cache.invalidateQueries({ queryKey: root }),
  });
}
