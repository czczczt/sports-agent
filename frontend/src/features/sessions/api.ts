import { ApiError, client, responseData } from '@/shared/api';

async function ignoreNotFound(request: Promise<unknown>): Promise<void> {
  try {
    await request;
  } catch (err) {
    if (!(err instanceof ApiError && err.status === 404)) throw err;
  }
}

export const sessionsApi = {
  list: (signal?: AbortSignal) => responseData(client.GET('/api/auth/sessions', { signal })),
  revoke: (publicId: string) =>
    ignoreNotFound(
      client.DELETE('/api/auth/sessions/{public_id}', { params: { path: { public_id: publicId } } }),
    ),
  changePassword: async (body: { current_password: string; new_password: string }) => {
    await client.POST('/api/auth/change-password', { body });
  },
  revokeOthers: () => responseData(client.POST('/api/auth/sessions/revoke-others')),
};
