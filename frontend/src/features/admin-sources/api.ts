import type { AdminSourceUpdate } from '@/shared/api';
import { client, responseData } from '@/shared/api';

export const adminSourcesApi = {
  list: (signal?: AbortSignal) => responseData(client.GET('/api/admin/sources', { signal })),
  update: (sourceId: number, body: AdminSourceUpdate) =>
    responseData(
      client.PATCH('/api/admin/sources/{source_id}', { params: { path: { source_id: sourceId } }, body }),
    ),
};
