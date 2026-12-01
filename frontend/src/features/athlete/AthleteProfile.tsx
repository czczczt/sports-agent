import type { AthleteResultItem, AthleteSummary } from '@/shared/api';
import { paths } from '@/shared/config';
import { athleteMeta, dateRu, formatFullName, initials, plural } from '@/shared/lib';
import { useAuth } from '@/shared/session';
import { BackLink, Icon } from '@/shared/ui';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { athletesApi } from './api';
import styles from './AthleteProfile.module.css';
import { AthleteResults } from './AthleteResults';
import { AthleteTotals } from './AthleteTotals';
import { PaceChart } from './PaceChart';

interface AthleteProfileProps {
  summary: AthleteSummary;
  results: AthleteResultItem[];
}

export function AthleteProfile({ summary, results }: AthleteProfileProps): React.JSX.Element {
  const a = summary.athlete;
  const pbCount = summary.personal_bests.length;
  const { isAuthenticated, user } = useAuth();
  const cache = useQueryClient();

  const rawFullName =
    a.middle_name && !a.display_name.includes(a.middle_name)
      ? `${a.display_name} ${a.middle_name}`
      : a.display_name;
  const fullName = formatFullName(rawFullName);

  const isOwnProfile = user?.athlete_id === a.id;
  const hasLinkedAthlete = user?.athlete_id != null;

  const myReportsQuery = useQuery({
    queryKey: ['reports', 'my'],
    queryFn: ({ signal }) => athletesApi.myReports(signal),
    enabled: isAuthenticated && !hasLinkedAthlete,
  });

  const existingClaim = myReportsQuery.data?.find(
    (r) =>
      r.kind === 'link_me' && r.status !== 'accepted' && r.status !== 'resolved' && r.status !== 'rejected',
  );

  const claimMutation = useMutation({
    mutationFn: () =>
      athletesApi.claimMe(a.id, `Прошу привязать мой аккаунт к профилю спортсмена ${fullName} (ID ${a.id})`),
    onSuccess: () => {
      cache.invalidateQueries({ queryKey: ['reports', 'my'] });
    },
    onError: (err) => {
      if (err instanceof Error && 'status' in err && err.status === 409) {
        cache.invalidateQueries({ queryKey: ['reports', 'my'] });
      }
    },
  });

  const isConflict =
    claimMutation.isError &&
    claimMutation.error instanceof Error &&
    'status' in claimMutation.error &&
    claimMutation.error.status === 409;

  const claimSent = Boolean(existingClaim || claimMutation.isSuccess || isConflict);

  return (
    <>
      <BackLink to={paths.search}>Найти себя</BackLink>

      <section className="card profile-head">
        <div className={['row', styles.identity].join(' ')}>
          <span className="avatar avatar--lg" aria-hidden="true">
            {initials(a.display_name)}
          </span>
          <div className={styles.name}>
            <div className="row" style={{ alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
              <h1 className="h1 h1-sm">{fullName}</h1>
              {a.employee_status === 'confirmed' && (
                <span className="chip chip--sm chip--brand">Сотрудник Сбера</span>
              )}
            </div>
            <div className={['muted num', styles.meta].join(' ')}>{athleteMeta(a)}</div>
          </div>
        </div>

        {isAuthenticated && isOwnProfile && (
          <div className={styles.claimActions}>
            <span className={['btn btn--primary btn--lg', styles.ownProfileBadge].join(' ')}>Это вы</span>
          </div>
        )}

        {isAuthenticated && !isOwnProfile && !hasLinkedAthlete && (
          <div className={styles.claimActions}>
            <button
              type="button"
              className={
                claimSent ? ['btn btn--lg', styles.claimSentBtn].join(' ') : 'btn btn--primary btn--lg'
              }
              disabled={claimSent || claimMutation.isPending || myReportsQuery.isLoading}
              onClick={() => claimMutation.mutate()}
            >
              {claimSent ? 'Заявка уже отправлена' : claimMutation.isPending ? 'Отправка…' : 'Это я'}
            </button>
            {claimMutation.isError && !isConflict && (
              <div className="small" style={{ color: 'var(--color-danger)', marginTop: 4 }}>
                {claimMutation.error.message}
              </div>
            )}
          </div>
        )}
      </section>

      <div className="cols">
        <div className="cols__side">
          <div className="grid-2">
            <div className="card card--accent stat">
              <span className="stat__label stat__label--run">
                <Icon name="flag" className="icon-sm" />
                Старты
              </span>
              <span className="display-num num">{summary.total_starts}</span>
              <span className="small muted">
                {plural(summary.total_starts, 'финиш', 'финиша', 'финишей')}
              </span>
            </div>
            <div className="card stat">
              <span className="stat__label stat__label--brand">
                <Icon name="trophy" className="icon-sm" />
                Рекорды
              </span>
              <span className="display-num num">{pbCount}</span>
              <span className="small muted">
                {plural(pbCount, 'личный рекорд', 'личных рекорда', 'личных рекордов')}
              </span>
            </div>
          </div>

          <AthleteTotals athleteId={a.id} summary={summary} />

          <section className="card card--clip">
            <div className="card__head">
              <h2 className="h2">Личные рекорды</h2>
            </div>
            {pbCount ? (
              summary.personal_bests.map((pb) => (
                <div key={pb.norm_distance} className="list-row">
                  <div className={styles.name}>
                    <div className="list-row__title strong">{pb.distance_title}</div>
                    <div className="list-row__meta" title={pb.event_title}>
                      {dateRu(pb.event_date)} · {pb.event_title}
                    </div>
                  </div>
                  <div className="list-row__end">
                    <div className={['num strong', styles.subtitle].join(' ')}>{pb.time_formatted}</div>
                    <div className="list-row__meta num">{pb.pace_formatted}</div>
                  </div>
                </div>
              ))
            ) : (
              <div className={styles.empty}>
                <p className="small muted">Недостаточно данных.</p>
              </div>
            )}
          </section>

          <section className="card card--pad">
            <h2
              className={['h2', styles.chartTitle].join(' ')}
              data-populated={summary.dynamics.length || undefined}
            >
              Темп по стартам
            </h2>
            {summary.dynamics.length ? (
              <div className={['chart-box chart-box--sm', styles.chart].join(' ')}>
                <PaceChart data={summary.dynamics} />
              </div>
            ) : (
              <p className="small muted">Недостаточно данных для графика.</p>
            )}
          </section>
        </div>

        <div className="cols__main">
          <AthleteResults results={results} athleteId={a.id} />
        </div>
      </div>
    </>
  );
}
