import { usePendingAccessCount } from '@/features/admin-requests';
import { AuthCard, AuthModal } from '@/features/auth';
import { NAV_ITEMS, paths, type Section } from '@/shared/config';
import { useAuth } from '@/shared/session';
import { Icon, Loader } from '@/shared/ui';
import { Link, Outlet, ScrollRestoration, useMatches } from 'react-router-dom';
import { AdminMenu } from './AdminMenu';
import { AuthControls } from './AuthControls';
import { MobileMenu } from './MobileMenu';
import { NavBadge } from './NavBadge';
import { ThemeControls } from './ThemeControls';

export interface RouteHandle {
  section?: Section;
  pageClass?: string;
  isPublic?: boolean;
}

function useRouteHandle(): RouteHandle {
  const matches = useMatches();
  const handle: RouteHandle = {};
  for (const m of matches) Object.assign(handle, typeof m.handle === 'object' ? m.handle : {});
  return handle;
}

export function AppLayout(): React.JSX.Element {
  const { section = 'search', pageClass, isPublic } = useRouteHandle();
  const { user, isAdmin, isLoading } = useAuth();
  const pendingCount = usePendingAccessCount(isAdmin || user?.role === 'captain');
  const badgeFor = (s: Section) => (s === 'manage' ? pendingCount : 0);
  const current = (s: Section) => (s === section ? 'page' : undefined);
  const visibleNavItems = NAV_ITEMS.filter((item) => {
    if (item.section === 'status' || item.section === 'collection') return isAdmin;
    if (item.section === 'agent') return isAdmin;
    if (item.section === 'admin' || item.section === 'manage') return isAdmin || user?.role === 'captain';
    return true;
  }).map((item) => (item.captainTo && !isAdmin ? { ...item, to: item.captainTo } : item));

  const topItems = visibleNavItems.filter((item) => !item.group);
  const groupItems = visibleNavItems.filter((item) => item.group);

  if (isLoading) {
    return (
      <div className="auth-gate-loading">
        <Loader text="Загрузка…" inCard={false} />
      </div>
    );
  }

  if (!user && !isPublic) {
    return (
      <>
        <a href="#content" className="skip-link">
          К содержимому
        </a>
        <header className="app-header">
          <div className="app-header__inner">
            <Link to={paths.search} className="brand">
              <span className="brand__mark" aria-hidden="true">
                <Icon name="logo" />
              </span>
              <span className="brand__name">
                Рейтинг <br />
                спортсменов
              </span>
            </Link>
            <div className="app-header__right">
              <ThemeControls />
            </div>
          </div>
        </header>

        <main id="content" tabIndex={-1} className="page page--narrow auth-gate-page">
          <AuthCard />
        </main>
      </>
    );
  }

  return (
    <>
      <a href="#content" className="skip-link">
        К содержимому
      </a>
      <header className="app-header">
        <div className="app-header__inner">
          <Link to={paths.search} className="brand">
            <span className="brand__mark" aria-hidden="true">
              <Icon name="logo" />
            </span>
            <span className="brand__name">
              Рейтинг <br />
              спортсменов
            </span>
          </Link>
          {user && (
            <nav className="top-nav" aria-label="Разделы">
              {topItems.map((item) => (
                <Link key={item.section} to={item.to} aria-current={current(item.section)}>
                  {item.label}
                  <NavBadge count={badgeFor(item.section)} />
                </Link>
              ))}
              {groupItems.length === 1 && groupItems[0] && (
                <Link to={groupItems[0].to} aria-current={current(groupItems[0].section)}>
                  {groupItems[0].label}
                  <NavBadge count={badgeFor(groupItems[0].section)} />
                </Link>
              )}
              {groupItems.length > 1 && (
                <AdminMenu items={groupItems} section={section} badgeFor={badgeFor} />
              )}
            </nav>
          )}
          <div className="app-header__right">
            {user ? (
              <>
                <div className="desktop-account">
                  <AuthControls />
                </div>
                <MobileMenu
                  items={visibleNavItems.filter((item) => !item.mobile)}
                  section={section}
                  badgeFor={badgeFor}
                />
              </>
            ) : (
              <AuthControls />
            )}
            <ThemeControls />
          </div>
        </div>
      </header>

      <main id="content" tabIndex={-1} className={pageClass ? `page ${pageClass}` : 'page'}>
        <Outlet />
      </main>

      {user && (
        <nav className={isAdmin ? 'bottom-nav bottom-nav--admin' : 'bottom-nav'} aria-label="Разделы">
          {visibleNavItems
            .filter((item) => item.mobile)
            .map((item) => (
              <Link key={item.section} to={item.to} aria-current={current(item.section)}>
                <Icon name={item.icon} />
                <span>{item.shortLabel ?? item.label}</span>
              </Link>
            ))}
        </nav>
      )}

      <AuthModal />
      <ScrollRestoration />
    </>
  );
}
