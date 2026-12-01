import { AdminSourcesView } from '@/features/admin-sources';
import { SITE_TITLE, useDocumentTitle } from '@/shared/hooks';

export function AdminSourcesPage(): React.JSX.Element {
  useDocumentTitle(`Источники данных · ${SITE_TITLE}`);
  return <AdminSourcesView />;
}
