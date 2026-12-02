import { useAuth } from '@/shared/session';
import { Button, EmptyState, ErrorState, Icon, Loader, PageHeader, Segmented, Toolbar } from '@/shared/ui';
import { sportTitle } from '@/shared/lib';
import { useSearchParams } from 'react-router-dom';
import { z } from 'zod';
import { AccessCard } from './AccessCard';
import styles from './AdminRequestsView.module.css';
import { Filter, toOptions } from './Filter';
import { LinkModeration } from './LinkModeration';
import { ReportCard } from './ReportCard';
import { VerifyQueue } from './VerifyQueue';
import { usePendingAccessCount } from './usePendingCount';
import { useModeration } from './useModeration';

const sections = [
  { value: 'access', label: 'Заявки на доступ' },
  { value: 'reports', label: 'Обращения' },
  { value: 'links', label: 'Привязки результатов' },
  { value: 'unverified', label: 'Очередь «не проверен»' },
] as const;

const statuses = {
  access: { pending: 'Ожидают', active: 'Одобренные', rejected: 'Отклонённые', all: 'Все' },
  reports: {
    new: 'Новые',
    accepted: 'Принятые',
    resolved: 'Выполненные',
    rejected: 'Отклонённые',
    all: 'Все',
  },
};

export function AdminRequestsView(): React.JSX.Element {
  const { user, isAdmin, openAuthModal } = useAuth();
  const isModerator = isAdmin || user?.role === 'captain';

  const [searchParams, setSearchParams] = useSearchParams();
  const currentTab = z
    .enum(['access', 'reports', 'links', 'unverified'])
    .catch('access')
    .parse(searchParams.get('tab'));
  const accessFilter = searchParams.get('access_status') ?? 'pending';
  const reportsFilter = searchParams.get('report_status') ?? 'new';

  const { accessItems, reportItems, active } = useModeration(
    currentTab,
    accessFilter,
    reportsFilter,
    isModerator,
  );
  const { isLoading: loading, error, refetch: loadData } = active;
  const pending = usePendingAccessCount(isModerator);

  if (!isModerator) {
    return (
      <div className="card empty agent-auth-guard">
        <span className="empty__icon">
          <Icon name="user" />
        </span>
        <div className="strong">Требуются права модератора</div>
        <p className="small muted">
          Для просмотра и утверждения заявок требуется учётная запись администратора или капитана.
        </p>
        {!user && (
          <Button variant="primary" onClick={openAuthModal}>
            Войти
          </Button>
        )}
      </div>
    );
  }

  const setFilter = (key: string, value: string) => {
    const next = new URLSearchParams(searchParams);
    next.set(key, value);
    setSearchParams(next);
  };

  const tabOptions = sections.map(({ value, label }) => ({
    value,
    label: value === 'access' && pending > 0 ? `${label} (${pending})` : label,
  }));

  return (
    <>
      <PageHeader
        tabs={
          <Segmented
            kind="tab"
            aria-label="Раздел модерации"
            options={tabOptions}
            value={currentTab}
            onChange={(value) => setFilter('tab', value)}
          />
        }
        title={
          <>
            Модерация заявок
            {user?.role === 'captain' && (
              <span className="chip chip--sm chip--brand">
                Капитан ({user.captain_sports?.map(sportTitle).join(', ') || 'вид не назначен'})
              </span>
            )}
          </>
        }
        description="Регистрация, обращения спортсменов и проверка сотрудников в топе рейтинга."
      />

      {(currentTab === 'access' || currentTab === 'reports') && (
        <Toolbar className={styles.toolbar} aria-label="Фильтры">
          <Filter
            label="Статус"
            options={toOptions(statuses[currentTab])}
            value={currentTab === 'access' ? accessFilter : reportsFilter}
            onChange={(value) =>
              setFilter(currentTab === 'access' ? 'access_status' : 'report_status', value)
            }
          />
        </Toolbar>
      )}

      {currentTab === 'unverified' ? (
        <VerifyQueue />
      ) : currentTab === 'links' ? (
        <LinkModeration />
      ) : error ? (
        <ErrorState error={error} onRetry={loadData} />
      ) : loading ? (
        <Loader text="Загрузка списка заявок…" />
      ) : currentTab === 'access' ? (
        accessItems.length === 0 ? (
          <EmptyState
            title="Заявок на доступ не найдено"
            text="С выбранным статусом в системе нет заявок пользователей."
          />
        ) : (
          <div className={['grid-cards', styles.list].join(' ')}>
            {accessItems.map((req) => (
              <AccessCard key={req.id} req={req} />
            ))}
          </div>
        )
      ) : reportItems.length === 0 ? (
        <EmptyState
          title="Обращений не найдено"
          text="С выбранным статусом в системе нет обращений пользователей."
        />
      ) : (
        <div className={['grid-cards', styles.list].join(' ')}>
          {reportItems.map((rep) => (
            <ReportCard key={rep.id} rep={rep} />
          ))}
        </div>
      )}
    </>
  );
}
