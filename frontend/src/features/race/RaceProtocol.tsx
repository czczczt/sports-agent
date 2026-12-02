import type { RacePage as RacePageData, RaceProtocolItem } from '@/shared/api';
import { paths, TRIATHLON_SPLITS } from '@/shared/config';
import { useAuth } from '@/shared/session';
import { EmptyState } from '@/shared/ui';
import { ProtocolListRow } from './ProtocolListRow';
import { ProtocolSearch } from './ProtocolSearch';
import { ProtocolTableRow } from './ProtocolTableRow';
import styles from './RaceDetail.module.css';

interface RaceProtocolProps {
  data: RacePageData;
  athleteId: number | null;
  search: string;
  onSearch: (value: string) => void;
}
export function RaceProtocol({ data, athleteId, search, onSearch }: RaceProtocolProps): React.JSX.Element {
  const { race, results, pinned_athlete_result: pinned } = data;
  const { user } = useAuth();
  const employeesOnlyView = user?.role !== 'admin' && user?.role !== 'captain';
  const showSplits = [...results, ...(pinned ? [pinned] : [])].some((r) => r.splits?.length);
  const isMe = (r: RaceProtocolItem) =>
    !!athleteId && (r.athlete_id === athleteId || !!r.members?.some((m) => m.athlete_id === athleteId));
  return (
    <section className={['cols__main card card--clip', styles.protocol].join(' ')}>
      <div className="card__head">
        <h2 className="h2">Протокол</h2>
        <ProtocolSearch
          key={race.id}
          initial={search}
          onSearch={onSearch}
          resetTo={paths.race(race.id, athleteId)}
        />
      </div>

      {results.length || pinned ? (
        <>
          <div className={showSplits ? `table-wrap ${styles.wideOnly}` : 'table-wrap only-desktop'}>
            <table className={['table', styles.table].join(' ')}>
              <thead>
                <tr>
                  <th scope="col">Место</th>
                  <th scope="col">Место (пол)</th>
                  <th scope="col">Место (возраст)</th>
                  <th scope="col">Участник</th>
                  {!showSplits && <th scope="col">Пол / возраст</th>}
                  <th scope="col">Время в протоколе</th>
                  {!showSplits && <th scope="col">Пистолетное</th>}
                  {!showSplits && <th scope="col">Темп</th>}
                  {showSplits &&
                    TRIATHLON_SPLITS.map((sp) => (
                      <th key={sp.code} scope="col">
                        {sp.label}
                      </th>
                    ))}
                  <th scope="col">Баллы</th>
                  <th scope="col">Статус</th>
                </tr>
              </thead>
              <tbody>
                {pinned && (
                  <>
                    <ProtocolTableRow r={pinned} isMe showSplits={showSplits} />
                    <tr className="gap-row">
                      <td className="muted gap-row__dots">
                        &bull;
                        <br />
                        &bull;
                        <br />
                        &bull;
                      </td>
                      <td colSpan={showSplits ? 6 + TRIATHLON_SPLITS.length : 9} className="gap-row__rest" />
                    </tr>
                  </>
                )}
                {results.map((r) => (
                  <ProtocolTableRow key={r.result_id} r={r} isMe={isMe(r)} showSplits={showSplits} />
                ))}
              </tbody>
            </table>
          </div>

          <div className={showSplits ? styles.narrowOnly : 'only-mobile'}>
            {pinned && (
              <>
                <ProtocolListRow r={pinned} isMe />
                <div className="list-row list-row--place list-row--gap">
                  <span className="muted">
                    &bull;
                    <br />
                    &bull;
                    <br />
                    &bull;
                  </span>
                  <div />
                </div>
              </>
            )}
            {results.map((r) => (
              <ProtocolListRow key={r.result_id} r={r} isMe={isMe(r)} />
            ))}
          </div>
        </>
      ) : (
        <EmptyState
          inCard={false}
          text={
            search
              ? `По запросу «${search}» никого нет.`
              : employeesOnlyView
                ? 'Сторонние участники скрыты в соответствии с политикой ПДн. Среди финишеров этого старта нет сотрудников Сбера.'
                : 'Протокол пуст.'
          }
        />
      )}
    </section>
  );
}
