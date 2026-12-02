import { AdminOnly, PageHeader } from '@/shared/ui';
import { ClubPatterns } from './ClubPatterns';
import { ClubReportPanel } from './ClubReport';
import { RerunPanel } from './RerunPanel';

export function AdminClubsView(): React.JSX.Element {
  return (
    <AdminOnly>
      <PageHeader
        title="Клубы Сбера"
        description="Паттерны детектора, отчёт по сработавшим клубам и перезапуск после правок."
      />
      <div className="stack">
        <ClubPatterns />
        <ClubReportPanel />
        <RerunPanel />
      </div>
    </AdminOnly>
  );
}
