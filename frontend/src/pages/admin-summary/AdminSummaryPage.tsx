import { AdminSummaryView } from '@/features/admin-summary';
import { SITE_TITLE, useDocumentTitle } from '@/shared/hooks';

export function AdminSummaryPage(): React.JSX.Element {
  useDocumentTitle(`Сводка администратора · ${SITE_TITLE}`);
  return <AdminSummaryView />;
}
