import type { AdminRaceUpdate } from '@/shared/api';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { adminRacesApi } from './api';

function useRaceMutation<V, R>(raceId: number, fn: (raceId: number, value: V) => Promise<R>) {
  const cache = useQueryClient();
  return useMutation({
    mutationFn: (value: V) => fn(raceId, value),
    onSuccess: () =>
      Promise.all([
        cache.invalidateQueries({ queryKey: ['race', raceId] }),
        cache.invalidateQueries({ queryKey: ['rating'] }),
      ]),
  });
}

export const useUpdateRace = (raceId: number) =>
  useRaceMutation(raceId, (id, body: AdminRaceUpdate) => adminRacesApi.update(id, body));

export const useDeleteProtocol = (raceId: number) =>
  useRaceMutation(raceId, (id) => adminRacesApi.deleteProtocol(id));

export const usePreviewImport = (raceId: number) =>
  useMutation({
    mutationFn: (v: { file: File; mapping?: Record<string, string> }) =>
      adminRacesApi.previewImport(raceId, v.file, v.mapping),
  });

export function useConfirmImport(raceId: number) {
  const cache = useQueryClient();
  return useMutation({
    mutationFn: (draftToken: string) => adminRacesApi.confirmImport(raceId, draftToken),
    onSuccess: () =>
      Promise.all([
        cache.invalidateQueries({ queryKey: ['race'] }),
        cache.invalidateQueries({ queryKey: ['rating'] }),
      ]),
  });
}
