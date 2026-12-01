import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { ratingApi } from './api';

export const ratingKey = (
  sport: string,
  asOf: string | null,
  gender: string | null,
  athleteId: number | null,
  ageGroup: string | null,
  period: string | null,
) => ['rating', sport, asOf, gender, athleteId, ageGroup, period] as const;

export function useRating(
  sport: string = 'run',
  asOf: string | null = null,
  gender: string | null = null,
  athleteId: number | null = null,
  ageGroup: string | null = null,
  period: string | null = null,
) {
  return useQuery({
    queryKey: ratingKey(sport, asOf, gender, athleteId, ageGroup, period),
    placeholderData: keepPreviousData,
    queryFn: ({ signal }) =>
      ratingApi.page(
        {
          sport,
          as_of: period ? null : asOf,
          gender,
          athlete_id: athleteId,
          age_group: ageGroup,
          period: period ?? undefined,
        },
        signal,
      ),
  });
}
