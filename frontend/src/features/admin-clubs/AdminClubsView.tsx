import { AdminOnly } from '@/shared/ui';
import { ClubPatterns } from './ClubPatterns';
import { ClubReportPanel } from './ClubReport';
import { RerunPanel } from './RerunPanel';

export function AdminClubsView(): React.JSX.Element {
  return (
    <AdminOnly>
      <div className="page-head">
        <div className="page-head__text">
          <h1 className="h1 h1-sm">Клубы Сбера</h1>
          <p className="lead">Паттерны детектора, отчёт по сработавшим клубам и перезапуск после правок.</p>
        </div>
      </div>
      <div className="stack">
        <ClubPatterns />
        <ClubReportPanel />
        <RerunPanel />
      </div>
    </AdminOnly>
  );
}
