import { Button } from '@/shared/ui';
import styles from './AdminClubs.module.css';
import { useRerun, useRerunStatus } from './useAdminClubs';

const jobTitle: Record<string, string> = {
  todo: 'В очереди',
  doing: 'Выполняется',
  succeeded: 'Завершён',
  failed: 'Завершился ошибкой',
  cancelled: 'Отменён',
  aborting: 'Останавливается',
  aborted: 'Остановлен',
};

export function RerunPanel(): React.JSX.Element {
  const status = useRerunStatus();
  const rerun = useRerun();
  const job = status.data?.job_status ?? null;
  const running = job === 'todo' || job === 'doing';
  const summary = status.data?.summary as Record<string, number> | null | undefined;

  return (
    <section className={`card ${styles.panel}`} aria-labelledby="rerun-title">
      <h2 id="rerun-title" className="h2">
        Перезапуск детектора
      </h2>
      <p className="small muted">
        Пересчитывает клубы по всем необезличенным строкам: привязывает строки без связи, а спортсменов, у
        которых клуб больше не подходит, помечает для проверки капитаном. Никого не удаляет.
      </p>
      <div className="admin-actions">
        <Button
          variant="primary"
          icon="refresh"
          disabled={rerun.isPending || running}
          onClick={() => rerun.mutate()}
        >
          Перезапустить детектор
        </Button>
        {job && (
          <span className="chip chip--sm" role="status">
            {jobTitle[job] ?? job}
          </span>
        )}
      </div>
      {rerun.error && (
        <div className="admin-notice" data-error role="alert">
          {rerun.error.message}
        </div>
      )}
      {status.error && (
        <div className="admin-notice" data-error role="alert">
          {status.error.message}
        </div>
      )}
      {summary && (
        <dl className="small">
          <div>
            Последний прогон: привязано строк — {summary.rows_linked ?? 0}, спортсменов на проверку —{' '}
            {summary.athletes_flagged ?? 0}, клубов обновлено — {summary.clubs_updated ?? 0}
            {status.data?.finished_at ? ` (${status.data.finished_at.slice(0, 16)})` : ''}
          </div>
        </dl>
      )}
    </section>
  );
}
