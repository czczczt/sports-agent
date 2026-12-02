import { client, responseData } from '@/shared/api';

export const ratingApi = {
  page: (
    params: {
      sport?: string;
      as_of?: string | null;
      gender?: string | null;
      athlete_id?: number | null;
      search?: string | null;
      age_from?: number | null;
      age_to?: number | null;
      date_from?: string | null;
      date_to?: string | null;
      employee?: 'confirmed' | 'active' | 'former';
      period?: string;
    },
    signal?: AbortSignal,
  ) => responseData(client.GET('/api/rating', { params: { query: params }, signal })),
};
