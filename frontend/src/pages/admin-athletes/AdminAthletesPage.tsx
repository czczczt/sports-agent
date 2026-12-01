import { AdminAthletesView } from '@/features/admin-athletes';
import { SITE_TITLE, useDocumentTitle } from '@/shared/hooks';

export function AdminAthletesPage(): React.JSX.Element {
  useDocumentTitle(`Спортсмены · ${SITE_TITLE}`);
  return <AdminAthletesView />;
}
