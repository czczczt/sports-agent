import { AdminClubsView } from '@/features/admin-clubs';
import { SITE_TITLE, useDocumentTitle } from '@/shared/hooks';

export function AdminClubsPage(): React.JSX.Element {
  useDocumentTitle(`Клубы Сбера · ${SITE_TITLE}`);
  return <AdminClubsView />;
}
