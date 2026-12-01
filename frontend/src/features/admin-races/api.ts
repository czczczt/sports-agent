import type { AdminRaceUpdate, ManualProtocolRow } from '@/shared/api';
import { client, responseData } from '@/shared/api';

export const adminRacesApi = {
  update: (raceId: number, body: AdminRaceUpdate) =>
    responseData(client.PATCH('/api/admin/races/{race_id}', { params: { path: { race_id: raceId } }, body })),
  manualUpload: (raceId: number, rows: ManualProtocolRow[]) =>
    responseData(
      client.POST('/api/admin/races/{race_id}/manual-upload', {
        params: { path: { race_id: raceId } },
        body: { rows },
      }),
    ),
  deleteProtocol: (raceId: number) =>
    responseData(
      client.DELETE('/api/admin/races/{race_id}/protocol', { params: { path: { race_id: raceId } } }),
    ),
};
