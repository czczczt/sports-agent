import type { AdminRaceUpdate, ManualProtocolRow } from '@/shared/api';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { adminRacesApi } from './api';

function useRaceMutation<V, R>(raceId: number, fn: (raceId: number, value: V) => Promise<R>) {
  const cache = useQueryClient();
  return useMutation({
    mutationFn: (value: V) => fn(raceId, value),
    onSuccess: () => cache.invalidateQueries({ queryKey: ['race', raceId] }),
  });
}

export const useUpdateRace = (raceId: number) =>
  useRaceMutation(raceId, (id, body: AdminRaceUpdate) => adminRacesApi.update(id, body));

export const useManualUpload = (raceId: number) =>
  useRaceMutation(raceId, (id, rows: ManualProtocolRow[]) => adminRacesApi.manualUpload(id, rows));

export const useDeleteProtocol = (raceId: number) =>
  useRaceMutation(raceId, (id) => adminRacesApi.deleteProtocol(id));
