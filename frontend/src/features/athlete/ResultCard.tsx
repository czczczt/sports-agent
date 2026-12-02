import type { AthleteResultItem } from '@/shared/api';
import { paths } from '@/shared/config';
import { dateRu, fixed1, hms, sourceName, sportAccent, sportTitle } from '@/shared/lib';
import { Icon } from '@/shared/ui';
import { useId, useState, type CSSProperties, type MouseEvent } from 'react';
import { Link } from 'react-router-dom';
import { BreakdownPanel } from './BreakdownPanel';
import { PacePills } from './PacePills';
import styles from './ResultCard.module.css';

interface ResultCardProps {
  result: AthleteResultItem;
  athleteId: number;
}

export function ResultCard({ result: r, athleteId }: ResultCardProps): React.JSX.Element {
  const [open, setOpen] = useState(false);
  const [mounted, setMounted] = useState(false);
  const panelId = useId();
  const accent = sportAccent(r.sport);
  const hasBreakdown = r.rating_points != null && Boolean(r.rating_breakdown);
  const hasDetails = hasBreakdown || Boolean(r.splits?.length);
  const style = { '--accent': accent.color, '--accent-soft': accent.soft } as CSSProperties;

  const toggle = () => {
    setMounted(true);
    setOpen((v) => !v);
  };
  const onHeaderClick = (event: MouseEvent) => {
    if (hasDetails && !(event.target as HTMLElement).closest('a, button')) toggle();
  };

  return (
    <li className={styles.card} style={style}>
      {/* eslint-disable-next-line jsx-a11y/click-events-have-key-events, jsx-a11y/no-static-element-interactions -- почему: клавиатурный доступ даёт кнопка-шеврон, клик по шапке лишь расширяет область нажатия */}
      <div className={styles.header} data-toggleable={hasDetails || undefined} onClick={onHeaderClick}>
        <div className={styles.main}>
          <div className={styles.top}>
            <div className={styles.head}>
              <Link to={paths.race(r.race_id, athleteId)} className={styles.title}>
                {r.event_title}
              </Link>
              <div className={styles.chips}>
                <span className="muted num">{dateRu(r.event_date)}</span>
                <span className={styles.chipSport}>{sportTitle(r.sport)}</span>
                {r.team_name && <span className={styles.chipLine}>Эстафета «{r.team_name}»</span>}
                <span className={styles.chipLine}>{r.distance_name}</span>
                {r.source_name && <span className={styles.chipLine}>{sourceName(r.source_name)}</span>}
              </div>
            </div>
            <dl className={styles.tiles}>
              <div className={styles.tile}>
                <dt>Время</dt>
                <dd className="num">
                  {r.time_formatted}
                  {!!r.gun_time_s && <div className={styles.sub}>пист. {hms(r.gun_time_s)}</div>}
                </dd>
              </div>
              <div className={[styles.tile, styles.tilePoints].join(' ')}>
                <dt>Баллы</dt>
                <dd className="num">
                  {r.rating_points != null ? (
                    fixed1(r.rating_points)
                  ) : (
                    <span className="muted" title={r.rating_reason || 'не в зачёте'}>
                      —
                    </span>
                  )}
                </dd>
              </div>
              <div className={styles.tile}>
                <dt>Место</dt>
                <dd className="num">
                  {r.place_abs || '—'}
                  {!!r.place_abs && !!r.total_participants && (
                    <span className={styles.of}> из {r.total_participants}</span>
                  )}
                  <div className={[styles.sub, styles.places].join(' ')}>
                    пол {r.place_gender || '—'} · возр. {r.place_age || '—'}
                    {!!r.place_age && r.age_group && ` (${r.age_group})`}
                  </div>
                </dd>
              </div>
            </dl>
          </div>
          <PacePills result={r} />
        </div>
        {hasDetails && (
          <button
            type="button"
            className={styles.toggle}
            aria-expanded={open}
            aria-controls={panelId}
            aria-label={open ? 'Скрыть расчёт баллов' : 'Показать расчёт баллов'}
            onClick={toggle}
          >
            <span className={styles.chevron}>
              <Icon name="chevron-down" />
            </span>
          </button>
        )}
      </div>
      <div id={panelId} className={styles.collapse} data-open={open}>
        <div className={styles.collapseInner}>{mounted && hasDetails && <BreakdownPanel result={r} />}</div>
      </div>
    </li>
  );
}
