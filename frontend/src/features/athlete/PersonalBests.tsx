import type { AthleteResultItem, PersonalBestItem } from '@/shared/api';
import { paths } from '@/shared/config';
import { dateRu } from '@/shared/lib';
import { Button, Modal } from '@/shared/ui';
import { useState } from 'react';
import { Link } from 'react-router-dom';
import styles from './AthleteProfile.module.css';

interface PersonalBestsProps {
  bests: PersonalBestItem[];
  results: AthleteResultItem[];
  athleteId: number;
}

function raceIdOf(pb: PersonalBestItem, results: AthleteResultItem[]): number | null {
  const hit = results.find(
    (r) =>
      r.event_title === pb.event_title &&
      r.event_date === pb.event_date &&
      r.time_formatted === pb.time_formatted,
  );
  return hit?.race_id ?? null;
}

export function PersonalBests({ bests, results, athleteId }: PersonalBestsProps): React.JSX.Element {
  const [open, setOpen] = useState(false);
  const multisportOnly = results.length > 0 && results.every((r) => r.sport === 'triathlon');
  return (
    <section className="card card--clip">
      <div className="card__head">
        <h2 className="h2">Личные рекорды</h2>
        {bests.length > 0 && (
          <Button
            variant="ghost"
            icon="expand"
            className={styles.expandBtn}
            aria-label="Развернуть личные рекорды"
            aria-haspopup="dialog"
            onClick={() => setOpen(true)}
          >
            Развернуть
          </Button>
        )}
      </div>
      {bests.length ? (
        bests.map((pb) => (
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
          {multisportOnly && <p className="small muted">Рекорды считаются по беговым дистанциям</p>}
        </div>
      )}
      <Modal open={open} onClose={() => setOpen(false)} title="Личные рекорды">
        <div
          className={['scroll-hint', styles.pbWrap].join(' ')}
          role="region"
          // eslint-disable-next-line jsx-a11y/no-noninteractive-tabindex -- почему: прокручиваемая область должна прокручиваться с клавиатуры
          tabIndex={0}
          aria-label="Таблица личных рекордов"
        >
          <table className={['table', styles.pbTable].join(' ')}>
            <thead>
              <tr>
                <th scope="col">Дистанция</th>
                <th scope="col" className="right">
                  Время
                </th>
                <th scope="col" className="right">
                  Темп
                </th>
                <th scope="col">Дата</th>
                <th scope="col">Старт</th>
              </tr>
            </thead>
            <tbody>
              {bests.map((pb) => {
                const raceId = raceIdOf(pb, results);
                return (
                  <tr key={pb.norm_distance}>
                    <td className="strong nowrap">{pb.distance_title}</td>
                    <td className="num right strong nowrap">{pb.time_formatted}</td>
                    <td className="num right nowrap">{pb.pace_formatted}</td>
                    <td className="num nowrap">{dateRu(pb.event_date)}</td>
                    <td>
                      {raceId != null ? (
                        <Link to={paths.race(raceId, athleteId)}>{pb.event_title}</Link>
                      ) : (
                        pb.event_title
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </Modal>
    </section>
  );
}
