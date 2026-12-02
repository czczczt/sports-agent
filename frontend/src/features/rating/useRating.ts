import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { ratingApi } from './api';

export type EmployeeFilter = 'all' | 'confirmed' | 'active' | 'former';

export interface RatingFilters {
  sport: string;
  asOf: string | null;
  gender: string | null;
  athleteId: number | null;
  ageFrom: number | null;
  ageTo: number | null;
  period: string | null;
  dateFrom: string | null;
  dateTo: string | null;
  employee: EmployeeFilter;
}

export const ratingKey = (filters: RatingFilters) => ['rating', filters] as const;

export function useRating(filters: RatingFilters, enabled: boolean = true) {
  return useQuery({
    queryKey: ratingKey(filters),
    placeholderData: keepPreviousData,
    enabled,
    queryFn: ({ signal }) =>
      ratingApi.page(
        {
          sport: filters.sport,
          as_of: filters.asOf,
          gender: filters.gender,
          athlete_id: filters.athleteId,
          age_from: filters.ageFrom,
          age_to: filters.ageTo,
          period: filters.period ?? undefined,
          date_from: filters.dateFrom,
          date_to: filters.dateTo,
          employee: filters.employee === 'all' ? undefined : filters.employee,
        },
        signal,
      ),
  });
}
