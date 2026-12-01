import { client, responseData } from '@/shared/api';

export const ratingApi = {
  page: (
    params: {
      sport?: string;
      as_of?: string | null;
      gender?: string | null;
      athlete_id?: number | null;
      search?: string | null;
      age_group?: string | null;
      period?: string;
    },
    signal?: AbortSignal,
  ) => responseData(client.GET('/api/rating', { params: { query: params }, signal })),
};
