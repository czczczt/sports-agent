import type { AdminAthleteCreate, AdminAthleteUpdate } from '@/shared/api';
import { client, pagedData, responseData } from '@/shared/api';

export interface AthleteFilters {
  query: string;
  employeeStatus: string;
  hidden: string;
  offset: number;
}

export const adminAthletesApi = {
  list: (filters: AthleteFilters, limit: number, signal?: AbortSignal) =>
    pagedData(
      client.GET('/api/admin/athletes', {
        params: {
          query: {
            query: filters.query || undefined,
            employee_status: filters.employeeStatus || undefined,
            is_hidden: filters.hidden ? filters.hidden === 'true' : undefined,
            limit,
            offset: filters.offset,
          },
        },
        signal,
      }),
      filters.offset,
    ),
  detail: (athleteId: number, signal?: AbortSignal) =>
    responseData(
      client.GET('/api/admin/athletes/{athlete_id}', { params: { path: { athlete_id: athleteId } }, signal }),
    ),
  create: (body: AdminAthleteCreate) => responseData(client.POST('/api/admin/athletes', { body })),
  update: (athleteId: number, body: AdminAthleteUpdate) =>
    responseData(
      client.PATCH('/api/admin/athletes/{athlete_id}', { params: { path: { athlete_id: athleteId } }, body }),
    ),
  exclude: (athleteId: number) =>
    responseData(
      client.POST('/api/admin/athletes/{athlete_id}/exclude', {
        params: { path: { athlete_id: athleteId } },
      }),
    ),
  restore: (athleteId: number) =>
    responseData(
      client.POST('/api/admin/athletes/{athlete_id}/restore', {
        params: { path: { athlete_id: athleteId } },
      }),
    ),
  importRoster: (file: File) =>
    responseData(
      client.POST('/api/admin/athletes/import', {
        body: { file: '' },
        bodySerializer: () => {
          const form = new FormData();
          form.append('file', file);
          return form;
        },
      }),
    ),
};
