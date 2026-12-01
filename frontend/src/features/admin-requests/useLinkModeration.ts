import type { LinkDecisionPayload, LinkGroupDecisionPayload } from '@/shared/api';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { adminApi } from './api';

export const LINK_PAGE_SIZE = 20;
const LINKS_KEY = ['moderation', 'links'] as const;

export function useLinkProposals(sport: string | undefined, page: number) {
  return useQuery({
    queryKey: [...LINKS_KEY, sport ?? 'all', page],
    queryFn: ({ signal }) => adminApi.linkProposals(sport, page * LINK_PAGE_SIZE, LINK_PAGE_SIZE, signal),
  });
}

function useInvalidateLinks() {
  const cache = useQueryClient();
  return () =>
    Promise.all([
      cache.invalidateQueries({ queryKey: LINKS_KEY }),
      cache.invalidateQueries({ queryKey: ['rating'] }),
    ]);
}

export function useLinkDecision() {
  const invalidate = useInvalidateLinks();
  return useMutation({
    mutationFn: ({ id, body }: { id: number; body: LinkDecisionPayload }) => adminApi.decideLink(id, body),
    onSuccess: invalidate,
  });
}

export function useLinkGroupDecision() {
  const invalidate = useInvalidateLinks();
  return useMutation({
    mutationFn: (body: LinkGroupDecisionPayload) => adminApi.decideLinks(body),
    onSuccess: invalidate,
  });
}
