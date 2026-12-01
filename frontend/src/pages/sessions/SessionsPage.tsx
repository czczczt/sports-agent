import { SessionsView } from '@/features/sessions';
import { SITE_TITLE, useDocumentTitle } from '@/shared/hooks';

export function SessionsPage(): React.JSX.Element {
  useDocumentTitle(`Мои сессии · ${SITE_TITLE}`);
  return <SessionsView />;
}
