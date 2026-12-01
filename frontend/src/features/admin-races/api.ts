import type { AdminRaceUpdate } from '@/shared/api';
import { client, responseData } from '@/shared/api';

export const adminRacesApi = {
  update: (raceId: number, body: AdminRaceUpdate) =>
    responseData(client.PATCH('/api/admin/races/{race_id}', { params: { path: { race_id: raceId } }, body })),
  previewImport: (raceId: number, file: File, mapping?: Record<string, string>) =>
    responseData(
      client.POST('/api/admin/races/{race_id}/manual-import/preview', {
        params: { path: { race_id: raceId } },
        body: { file: '' },
        bodySerializer: () => {
          const form = new FormData();
          form.append('file', file);
          if (mapping) form.append('mapping', JSON.stringify(mapping));
          return form;
        },
      }),
    ),
  confirmImport: (raceId: number, draftToken: string) =>
    responseData(
      client.POST('/api/admin/races/{race_id}/manual-import/confirm', {
        params: { path: { race_id: raceId } },
        body: { draft_token: draftToken },
      }),
    ),
  deleteProtocol: (raceId: number) =>
    responseData(
      client.DELETE('/api/admin/races/{race_id}/protocol', { params: { path: { race_id: raceId } } }),
    ),
};
