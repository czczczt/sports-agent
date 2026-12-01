import { AdminSettingsView } from '@/features/admin-settings';
import { SITE_TITLE, useDocumentTitle } from '@/shared/hooks';

export function AdminSettingsPage(): React.JSX.Element {
  useDocumentTitle(`Системные настройки · ${SITE_TITLE}`);
  return <AdminSettingsView />;
}
