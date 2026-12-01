import { integer } from '@/shared/lib';
import { AsyncView, Disclosure, EmptyState } from '@/shared/ui';
import type { ClubStat } from './api';
import styles from './AdminClubs.module.css';
import { useAddPattern, useClubReport } from './useAdminClubs';

function ClubTable({ title, stats, action }: { title: string; stats: ClubStat[]; action: boolean }) {
  const add = useAddPattern();
  return (
    <div className="stack">
      <div className={`table-wrap ${styles.report}`}>
        <table className="table" aria-label={title}>
          <thead>
            <tr>
              <th scope="col">Клуб</th>
              <th scope="col" className="right">
                Строк
              </th>
              <th scope="col" className="right">
                Спортсменов
              </th>
              {action && <th scope="col">Действие</th>}
            </tr>
          </thead>
          <tbody>
            {stats.map((stat) => (
              <tr key={stat.club}>
                <td className={`strong ${styles.club}`}>{stat.club}</td>
                <td className="num right">{integer(stat.rows)}</td>
                <td className="num right">{integer(stat.athletes)}</td>
                {action && (
                  <td>
                    <button
                      type="button"
                      className="btn btn--sm btn--ghost"
                      aria-label={`В стоп-лист: ${stat.club}`}
                      disabled={add.isPending}
                      onClick={() =>
                        add.mutate({ kind: 'exclude', match: 'substring', pattern: stat.club.trim() })
                      }
                    >
                      В стоп-лист
                    </button>
                  </td>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {add.error && (
        <div className="admin-notice" data-error role="alert">
          {add.error.message}
        </div>
      )}
    </div>
  );
}

export function ClubReportPanel(): React.JSX.Element {
  const query = useClubReport();
  return (
    <section className={`card ${styles.panel}`} aria-labelledby="report-title">
      <h2 id="report-title" className="h2">
        Отчёт по клубам
      </h2>
      <p className="small muted">
        Названия клубов в необезличенных строках результатов. Ложное срабатывание уберите в стоп-лист одним
        нажатием и перезапустите детектор.
      </p>
      <AsyncView query={query} loadingText="Загрузка отчёта…">
        {(report) => (
          <>
            {report.matched.length === 0 ? (
              <EmptyState
                title="Совпадений нет"
                text="Ни одно название клуба не подошло под паттерны."
                inCard={false}
              />
            ) : (
              <ClubTable title="Сработавшие клубы" stats={report.matched} action />
            )}
            {report.near_misses.length > 0 && (
              <Disclosure summary={`Возможные пропуски (${report.near_misses.length})`}>
                <p className="small muted">
                  В названии есть «сб» или «sb», но детектор не сработал. Если это клуб Сбера, добавьте
                  паттерн.
                </p>
                <ClubTable title="Возможные пропуски" stats={report.near_misses} action={false} />
              </Disclosure>
            )}
          </>
        )}
      </AsyncView>
    </section>
  );
}
