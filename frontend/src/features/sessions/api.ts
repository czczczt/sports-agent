import { client, responseData } from '@/shared/api';

export const sessionsApi = {
  list: (signal?: AbortSignal) => responseData(client.GET('/api/auth/sessions', { signal })),
  revoke: (publicId: string) =>
    responseData(
      client.DELETE('/api/auth/sessions/{public_id}', { params: { path: { public_id: publicId } } }),
    ),
  revokeOthers: () => responseData(client.POST('/api/auth/sessions/revoke-others')),
};
