import type { AdminRaceUpdate } from '@/shared/api';
import { client, responseData } from '@/shared/api';

export const adminRacesApi = {
  async update(raceId: number, body: AdminRaceUpdate) {
    const result = await responseData(
      client.PATCH('/api/admin/races/{race_id}', {
        params: { path: { race_id: raceId } },
        body,
      }),
    );
    if (!('job_id' in result)) return result;
    for (let attempt = 0; attempt < 120; attempt += 1) {
      const job = await responseData(
        client.GET('/api/admin/races/{race_id}/corrections/{job_id}', {
          params: { path: { race_id: raceId, job_id: result.job_id } },
        }),
      );
      if (job.status === 'succeeded' && job.race) return job.race;
      if (!['todo', 'doing'].includes(job.status)) {
        throw new Error('Не удалось пересчитать рейтинг. Обновите дистанцию и проверьте параметры.');
      }
      await new Promise((resolve) => setTimeout(resolve, 1000));
    }
    throw new Error('Пересчёт ещё не завершён. Обновите страницу позднее.');
  },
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
