import { paths } from '@/shared/config';
import { useAuth } from '@/shared/session';
import styles from './AdminLayout.module.css';
import { NavLink, Outlet } from 'react-router-dom';

const links = [
  { to: paths.adminSummary, label: 'Сводка', adminOnly: true },
  { to: paths.adminAthletes, label: 'Спортсмены', adminOnly: false },
  { to: paths.adminUsers, label: 'Пользователи', adminOnly: true },
  { to: paths.adminSources, label: 'Источники', adminOnly: true },
  { to: paths.adminClubs, label: 'Клубы Сбера', adminOnly: true },
  { to: paths.adminSettings, label: 'Настройки', adminOnly: true },
];

export function AdminLayout(): React.JSX.Element {
  const { isAdmin } = useAuth();
  return (
    <>
      <nav className={`rating-segment ${styles.nav}`} aria-label="Управление">
        {links
          .filter((link) => isAdmin || !link.adminOnly)
          .map((link) => (
            <NavLink key={link.to} to={link.to} className={({ isActive }) => (isActive ? 'is-active' : '')}>
              {link.label}
            </NavLink>
          ))}
      </nav>
      <Outlet />
    </>
  );
}
