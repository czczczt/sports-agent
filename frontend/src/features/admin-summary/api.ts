import { client, responseData } from '@/shared/api';

export const adminSummaryApi = {
  summary: (signal?: AbortSignal) => responseData(client.GET('/api/admin/summary', { signal })),
};
