import { paths } from '@/shared/config';
import { dateTimeRu, formatFullName, integer } from '@/shared/lib';
import { AdminOnly, AsyncView, EmptyState } from '@/shared/ui';
import { Link } from 'react-router-dom';
import styles from './AdminSummaryView.module.css';
import { useAdminSummary } from './useAdminSummary';

function SummaryPanel(): React.JSX.Element {
  const query = useAdminSummary(true);
  return (
    <AsyncView query={query} loadingText="Загрузка сводки…">
      {(data) => {
        const tiles = [
          {
            label: 'Заявки на доступ',
            value: data.pending_access_requests_count,
            to: `${paths.adminRequests}?tab=access`,
          },
          {
            label: 'Обращения',
            value: data.pending_reports_count,
            to: `${paths.adminRequests}?tab=reports`,
          },
          {
            label: 'Не проверены в топе',
            value: data.unverified_top_n_count,
            to: `${paths.adminRequests}?tab=unverified`,
          },
          {
            label: 'Трейлы без набора высоты',
            value: data.trails_without_elevation_count,
            to: paths.events,
          },
          { label: 'Сбои источников', value: data.failed_adapters_count, to: paths.status },
        ];
        return (
          <>
            <div className={styles.tiles}>
              {tiles.map((tile) => (
                <Link
                  key={tile.label}
                  to={tile.to}
                  className={`card ${styles.tile} ${tile.value > 0 ? styles.attention : ''}`}
                >
                  <span className={styles.value}>{integer(tile.value)}</span>
                  <span className="small muted">{tile.label}</span>
                </Link>
              ))}
            </div>
            <section className={styles.section} aria-labelledby="not-employee-log">
              <h2 id="not-employee-log" className="h2">
                Переводы в «не сотрудник» капитанами
              </h2>
              {data.captain_not_employee_changes.length === 0 ? (
                <EmptyState title="Переводов не было" text="Капитаны пока не меняли статус спортсменов." />
              ) : (
                <div className="card table-wrap">
                  <table className="table">
                    <thead>
                      <tr>
                        <th>Дата</th>
                        <th>Спортсмен</th>
                        <th>Капитан</th>
                        <th>Было</th>
                        <th>Комментарий</th>
                      </tr>
                    </thead>
                    <tbody>
                      {data.captain_not_employee_changes.map((item) => (
                        <tr key={item.audit_id}>
                          <td className="nowrap">{dateTimeRu(item.created_at)}</td>
                          <td>
                            <Link to={`${paths.adminAthletes}?athlete_id=${item.athlete_id}`}>
                              {formatFullName(item.athlete_name) || `ID ${item.athlete_id}`}
                            </Link>
                          </td>
                          <td>{item.moderator_username}</td>
                          <td>{item.old_status ?? '—'}</td>
                          <td>{item.comment ?? '—'}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>
          </>
        );
      }}
    </AsyncView>
  );
}

export function AdminSummaryView(): React.JSX.Element {
  return (
    <AdminOnly>
      <div className="page-head">
        <div className="page-head__text">
          <h1 className="h1 h1-sm">Сводка администратора</h1>
          <p className="lead">Очереди, требующие внимания, и журнал действий капитанов.</p>
        </div>
      </div>
      <SummaryPanel />
    </AdminOnly>
  );
}
