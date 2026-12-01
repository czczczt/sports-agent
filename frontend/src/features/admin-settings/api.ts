import type { AdminSettingKey } from '@/shared/api';
import { client, responseData } from '@/shared/api';

export const adminSettingsApi = {
  list: (signal?: AbortSignal) => responseData(client.GET('/api/admin/settings', { signal })),
  update: (key: AdminSettingKey, value: string | number) =>
    responseData(client.PATCH('/api/admin/settings', { body: { key, value } })),
};
