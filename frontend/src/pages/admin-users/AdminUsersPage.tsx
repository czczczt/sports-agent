import { AdminUsersView } from '@/features/admin-users';
import { SITE_TITLE, useDocumentTitle } from '@/shared/hooks';

export function AdminUsersPage(): React.JSX.Element {
  useDocumentTitle(`Пользователи и роли · ${SITE_TITLE}`);
  return <AdminUsersView />;
}
