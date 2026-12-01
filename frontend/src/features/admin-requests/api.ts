import type {
  AccessRequestDecisionPayload,
  LinkDecisionPayload,
  LinkGroupDecisionPayload,
  ReportDecisionPayload,
  VerifyQueueDecision,
} from '@/shared/api';
import { client, responseData } from '@/shared/api';

export const adminApi = {
  verifyQueue: (topN: number, sport: string | undefined, signal?: AbortSignal) =>
    responseData(
      client.GET('/api/admin/verify-queue', { params: { query: { top_n: topN, sport } }, signal }),
    ),
  decideVerification: (athleteId: number, body: VerifyQueueDecision) =>
    responseData(
      client.POST('/api/admin/verify-queue/{athlete_id}/decision', {
        params: { path: { athlete_id: athleteId } },
        body,
      }),
    ),
  accessRequests: (statusFilter?: string, signal?: AbortSignal) =>
    responseData(
      client.GET('/api/admin/access-requests', {
        params: { query: { status_filter: statusFilter || undefined } },
        signal,
      }),
    ),
  pendingCount: (signal?: AbortSignal) =>
    responseData(client.GET('/api/admin/access-requests/pending-count', { signal })),
  decideAccessRequest: (userId: number, body: AccessRequestDecisionPayload) =>
    responseData(
      client.POST('/api/admin/access-requests/{user_id}/decision', {
        params: { path: { user_id: userId } },
        body: body,
      }),
    ),
  reports: (statusFilter?: string, signal?: AbortSignal) =>
    responseData(
      client.GET('/api/reports', { params: { query: { status_filter: statusFilter || undefined } }, signal }),
    ),
  decideReport: (reportId: number, body: ReportDecisionPayload) =>
    responseData(
      client.POST('/api/reports/{report_id}/decision', {
        params: { path: { report_id: reportId } },
        body: body,
      }),
    ),
  linkProposals: (sport: string | undefined, offset: number, limit: number, signal?: AbortSignal) =>
    responseData(
      client.GET('/api/admin/link-moderation', { params: { query: { sport, offset, limit } }, signal }),
    ),
  linkPendingCount: (signal?: AbortSignal) =>
    responseData(client.GET('/api/admin/link-moderation/pending-count', { signal })),
  decideLink: (id: number, body: LinkDecisionPayload) =>
    responseData(
      client.POST('/api/admin/link-moderation/{proposal_id}/decision', {
        params: { path: { proposal_id: id } },
        body,
      }),
    ),
  decideLinks: (body: LinkGroupDecisionPayload) =>
    responseData(client.POST('/api/admin/link-moderation/decisions', { body })),
};
