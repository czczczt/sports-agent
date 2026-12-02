import { routes as routePaths } from '@/shared/config';
import { ErrorState, Loader, NotFound } from '@/shared/ui';
import {
  createBrowserRouter,
  Navigate,
  useLocation,
  useParams,
  useRouteError,
  type RouteObject,
} from 'react-router-dom';
import { AdminLayout } from './AdminLayout';
import { AppLayout, type RouteHandle } from './AppLayout';

function RouteError(): React.JSX.Element {
  const error = useRouteError();
  return (
    <main className="page">
      <ErrorState
        error={error instanceof Error ? error : new Error('Не удалось открыть страницу')}
        onRetry={() => window.location.reload()}
      />
    </main>
  );
}

const handle = (h: RouteHandle) => h;

function LegacyRedirect({ to }: { to: string }): React.JSX.Element {
  const params = useParams();
  const { search, hash } = useLocation();
  const target = to.replace(/:(\w+)/g, (_, key: string) => params[key] ?? '');
  return <Navigate to={target + search + hash} replace />;
}

const legacyRedirects: RouteObject[] = [
  { path: '/rating-view', element: <LegacyRedirect to="/rating" /> },
  { path: '/rating-formula', element: <LegacyRedirect to="/rating/formula" /> },
  { path: '/events-view', element: <LegacyRedirect to="/events" /> },
  { path: '/events-view/:eventId', element: <LegacyRedirect to="/events/:eventId" /> },
  { path: '/races-view/:raceId', element: <LegacyRedirect to="/races/:raceId" /> },
  { path: '/athletes-view/:athleteId', element: <LegacyRedirect to="/athletes/:athleteId" /> },
];

export const routes: RouteObject[] = [
  {
    element: <AppLayout />,
    hydrateFallbackElement: <Loader />,
    errorElement: <RouteError />,
    children: [
      {
        path: routePaths.search,
        lazy: () => import('@/pages/search'),
        handle: handle({ section: 'search', pageClass: 'page--narrow' }),
      },
      {
        path: routePaths.status,
        lazy: () => import('@/pages/status'),
        handle: handle({ section: 'status' }),
      },
      {
        path: routePaths.resetPassword,
        lazy: () => import('@/pages/reset-password'),
        handle: handle({ section: 'search', pageClass: 'page--narrow', isPublic: true }),
      },
      {
        path: routePaths.athlete,
        lazy: () => import('@/pages/athlete'),
        handle: handle({ section: 'search' }),
      },
      {
        path: routePaths.rating,
        lazy: () => import('@/pages/rating'),
        handle: handle({ section: 'rating' }),
      },
      {
        path: routePaths.ratingFormula,
        lazy: () => import('@/pages/rating-formula'),
        handle: handle({ section: 'rating' }),
      },
      {
        path: routePaths.events,
        lazy: () => import('@/pages/events'),
        handle: handle({ section: 'events' }),
      },
      { path: routePaths.event, lazy: () => import('@/pages/event'), handle: handle({ section: 'events' }) },
      { path: routePaths.race, lazy: () => import('@/pages/race'), handle: handle({ section: 'events' }) },
      {
        path: routePaths.adminRequests,
        lazy: () => import('@/pages/admin-requests'),
        handle: handle({ section: 'admin' }),
      },
      {
        path: routePaths.admin,
        lazy: () => import('@/pages/admin-requests'),
        handle: handle({ section: 'admin' }),
      },
      {
        path: routePaths.adminCollection,
        lazy: () => import('@/pages/admin-collection'),
        handle: handle({ section: 'collection' }),
      },
      {
        path: routePaths.agentReview,
        lazy: () => import('@/pages/agent-review'),
        handle: handle({ section: 'agent' }),
      },
      {
        element: <AdminLayout />,
        handle: handle({ section: 'manage' }),
        children: [
          { path: routePaths.adminSummary, lazy: () => import('@/pages/admin-summary') },
          { path: routePaths.adminAthletes, lazy: () => import('@/pages/admin-athletes') },
          { path: routePaths.adminUsers, lazy: () => import('@/pages/admin-users') },
          { path: routePaths.adminSources, lazy: () => import('@/pages/admin-sources') },
          { path: routePaths.adminClubs, lazy: () => import('@/pages/admin-clubs') },
          { path: routePaths.adminSettings, lazy: () => import('@/pages/admin-settings') },
        ],
      },
      {
        path: routePaths.accountSessions,
        lazy: () => import('@/pages/sessions'),
        handle: handle({ section: 'account' }),
      },
      ...legacyRedirects,
      { path: '*', element: <NotFound />, handle: handle({ section: 'search' }) },
    ],
  },
];

export const router = createBrowserRouter(routes);
