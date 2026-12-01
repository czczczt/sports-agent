import type { components } from '@/shared/api';
import { client, responseData } from '@/shared/api';

export type ClubPattern = components['schemas']['ClubPatternOut'];
export type ClubPatternCreate = components['schemas']['ClubPatternCreate'];
export type ClubReport = components['schemas']['ClubReport'];
export type ClubStat = components['schemas']['ClubStat'];
export type RerunStatus = components['schemas']['RerunStatus'];

export const adminClubsApi = {
  patterns: (signal?: AbortSignal) => responseData(client.GET('/api/admin/club-patterns', { signal })),
  add: (body: ClubPatternCreate) => responseData(client.POST('/api/admin/club-patterns', { body })),
  remove: async (id: number) => {
    await client.DELETE('/api/admin/club-patterns/{pattern_id}', { params: { path: { pattern_id: id } } });
  },
  report: (signal?: AbortSignal) => responseData(client.GET('/api/admin/club-patterns/report', { signal })),
  rerunStatus: (signal?: AbortSignal) =>
    responseData(client.GET('/api/admin/club-patterns/rerun', { signal })),
  rerun: () => responseData(client.POST('/api/admin/club-patterns/rerun')),
};
