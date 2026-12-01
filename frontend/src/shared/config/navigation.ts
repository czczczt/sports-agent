import { paths } from './paths';
import type { IconName } from '@/shared/ui';

export type Section =
  'events' | 'rating' | 'search' | 'agent' | 'admin' | 'status' | 'collection' | 'manage' | 'account';

export interface NavItem {
  section: Section;
  to: string;
  label: string;
  icon: IconName;
  mobile: boolean;
  shortLabel?: string;
  group?: 'admin';
  captainTo?: string;
}

export const NAV_ITEMS: NavItem[] = [
  { section: 'events', to: paths.events, label: 'Старты', icon: 'calendar', mobile: true },
  { section: 'rating', to: paths.rating, label: 'Рейтинг', icon: 'trophy', mobile: true },
  { section: 'search', to: paths.search, label: 'Найти себя', icon: 'user', mobile: true },
  { section: 'admin', to: paths.adminRequests, label: 'Модерация', icon: 'shield-check', mobile: false },
  {
    section: 'agent',
    to: paths.agentReview,
    label: 'Правки агента',
    icon: 'spark',
    mobile: false,
    group: 'admin',
  },
  {
    section: 'collection',
    to: paths.adminCollection,
    label: 'Обновление данных',
    shortLabel: 'Данные',
    icon: 'spark',
    mobile: true,
    group: 'admin',
  },
  {
    section: 'manage',
    to: paths.adminSummary,
    captainTo: paths.adminAthletes,
    label: 'Управление',
    icon: 'settings',
    mobile: false,
    group: 'admin',
  },
  { section: 'status', to: paths.status, label: 'Статус', icon: 'pulse', mobile: false, group: 'admin' },
];
