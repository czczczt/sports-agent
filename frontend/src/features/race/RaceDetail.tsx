import type { RacePage as RacePageData } from '@/shared/api';
import { paths } from '@/shared/config';
import { dateRu, decimal, hms, integer, sportTitle } from '@/shared/lib';
import { BackLink, DistancePills, Icon } from '@/shared/ui';
import { Link } from 'react-router-dom';
import styles from './RaceDetail.module.css';
import { RaceProtocol } from './RaceProtocol';
import { RaceStatistics } from './RaceStatistics';

interface RaceDetailProps {
  data: RacePageData;
  activeRaceId: number;
  updating: boolean;
  athleteId: number | null;
  search: string;
  onSearch: (value: string) => void;
  headerExtra?: React.ReactNode;
}

export function RaceDetail({
  data,
  activeRaceId,
  updating,
  athleteId,
  search,
  onSearch,
  headerExtra,
}: RaceDetailProps): React.JSX.Element {
  const { race, event, competition, finishers_count: finishers, sber_finishers_count: sberFinishers } = data;
  const place = event?.place || event?.address;

  return (
    <>
      {event && <BackLink to={paths.event(event.id)}>{event.title}</BackLink>}

      <section className={`card card--clip ${styles.raceData}`} aria-busy={updating}>
        <div className="finish-flag" />
        <div className={styles.header}>
          <div className="chips">
            <span className="chip chip--run">
              <Icon name="run" className="icon-sm" />
              {sportTitle(race.sport ?? event?.sport ?? 'run')}
            </span>
          </div>
          <h1 className="h1 h1-sm">{race.name_raw}</h1>
          {event && (
            <div className="muted num">
              <Link to={paths.event(event.id)} className={styles.event}>
                {event.title}
              </Link>{' '}
              · {dateRu(event.date_begin)}
              {place && ` · ${place}`}
            </div>
          )}
          {race.sport === 'trail' && (
            <p>
              {race.elevation_gain_m == null
                ? 'Набор высоты (D+) не подтверждён. Баллы пока не начислены.'
                : race.elevation_gain_m === 0
                  ? 'D+ 0 м. Для начисления баллов нужен положительный набор.'
                  : `Набор высоты (D+) ${decimal(race.elevation_gain_m, 2)} м`}
            </p>
          )}
          {headerExtra}
          <div className={['grid-2', styles.metrics].join(' ')}>
            <div className="tile">
              <div className="tile__value num">{finishers ?? '—'}</div>
              <div className="tile__label">Всего финишировало</div>
            </div>
            <div className="tile">
              <div className="tile__value num">{sberFinishers ?? '—'}</div>
              <div className="tile__label">Сотрудников Сбера</div>
            </div>
            {competition && (
              <>
                <div className="tile">
                  <div className="tile__value num">{hms(competition.median_time_s)}</div>
                  <div className="tile__label">медиана</div>
                </div>
                <div className="tile">
                  <div className="tile__value num">{hms(competition.p25_time_s)}</div>
                  <div className="tile__label">граница топ-25%</div>
                </div>
              </>
            )}
            {!!race.distance_m && (
              <div className="tile">
                <div className="tile__value num">{integer(race.distance_m)} м</div>
                <div className="tile__label">длина</div>
              </div>
            )}
          </div>
        </div>
      </section>

      {event && event.races.length > 1 && (
        <DistancePills
          label="Дистанции старта"
          activeId={activeRaceId}
          items={event.races.map((r) => ({ id: r.id, label: r.name_raw, to: paths.race(r.id, athleteId) }))}
        />
      )}

      <div className={`cols ${styles.raceData}`} aria-busy={updating}>
        <RaceStatistics data={data} athleteId={athleteId} />
        <RaceProtocol data={data} athleteId={athleteId} search={search} onSearch={onSearch} />
      </div>
    </>
  );
}
