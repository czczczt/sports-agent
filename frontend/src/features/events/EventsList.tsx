import type { EventItem } from '@/shared/api';
import { paths } from '@/shared/config';
import { monthTitle, plural, sourceName } from '@/shared/lib';
import { Icon } from '@/shared/ui';
import { useLayoutEffect, useRef } from 'react';
import { Link } from 'react-router-dom';
import styles from './EventsList.module.css';

const monthKey = (ev: EventItem) => (ev.date_begin || '').slice(0, 7);

interface MonthGroup {
  key: string;
  title: string;
  items: EventItem[];
}

const groupByMonth = (events: EventItem[]): MonthGroup[] => {
  const groups: MonthGroup[] = [];
  for (const ev of events) {
    const key = monthKey(ev);
    const last = groups[groups.length - 1];
    if (last?.key === key) last.items.push(ev);
    else groups.push({ key, title: monthTitle(ev.date_begin), items: [ev] });
  }
  return groups;
};

const dateParts = (d?: string | null) => {
  if (!d || d.length < 10) return null;
  const month = new Intl.DateTimeFormat('ru-RU', { month: 'short', timeZone: 'UTC' })
    .format(new Date(`${d.slice(0, 10)}T00:00:00Z`))
    .replace('.', '');
  return { day: d.slice(8, 10).replace(/^0/, ''), month, year: d.slice(0, 4) };
};

interface EventsListProps {
  events: EventItem[];
}

function EventCard({ ev }: { ev: EventItem }): React.JSX.Element {
  const date = dateParts(ev.date_begin);
  const place = ev.place || ev.address;
  const count = ev.races.length;
  return (
    <li className={styles.card}>
      <div className={styles.date} aria-hidden={date ? undefined : true}>
        {date ? (
          <>
            <span className={styles.day}>{date.day}</span>
            <span className={styles.month}>{date.month}</span>
            <span className={styles.year}>{date.year}</span>
          </>
        ) : (
          '—'
        )}
      </div>
      <div className={styles.body}>
        <div className={styles.head}>
          <h3 className={styles.title}>
            <Link to={paths.event(ev.id)} className={styles.link}>
              {ev.title}
            </Link>
          </h3>
          {ev.status === 'planned' && <span className="chip chip--sm chip--primary">Запланирован</span>}
          {Boolean(ev.possible_duplicate_id) && (
            <span className="chip chip--sm chip--warning">Возможный дубль</span>
          )}
          {Boolean(ev.series_name) && <span className="chip chip--sm">{ev.series_name}</span>}
          {Boolean(ev.past_edition?.employees_total) && (
            <span className="chip chip--sm" title="Участников компании в прошлом выпуске">
              В прошлом: {ev.past_edition?.employees_total} сотр.
            </span>
          )}
        </div>
        <div className={styles.meta}>
          <span className="chip chip--sm">{sourceName(ev.source_name)}</span>
          {place && (
            <span className={styles.metaItem}>
              <Icon name="pin" className="icon-sm" />
              <span className={styles.place}>{place}</span>
            </span>
          )}
          <span className={styles.metaItem}>
            <Icon name="flag" className="icon-sm" />
            {count} {plural(count, 'дистанция', 'дистанции', 'дистанций')}
          </span>
        </div>
        {count > 0 && (
          <div className={styles.races}>
            {ev.races.map((r) => (
              <Link key={r.id} to={paths.race(r.id)} className={styles.race}>
                {r.name_raw}
                {!!r.total_count && <span className={styles.raceCount}>{r.total_count}</span>}
              </Link>
            ))}
          </div>
        )}
      </div>
    </li>
  );
}

export function EventsList({ events }: EventsListProps): React.JSX.Element {
  const ref = useRef<HTMLDivElement>(null);
  useLayoutEffect(() => {
    const header = document.querySelector<HTMLElement>('.app-header');
    const el = ref.current;
    if (!header || !el) return;
    const sync = () => el.style.setProperty('--sticky-top', `${header.getBoundingClientRect().height}px`);
    sync();
    const ro = new ResizeObserver(sync);
    ro.observe(header);
    return () => ro.disconnect();
  }, []);

  return (
    <div ref={ref} className={styles.groups}>
      {groupByMonth(events).map((group) => (
        <section key={group.key} className={styles.group} aria-label={group.title}>
          <h2 className={styles.monthHeading}>{group.title}</h2>
          <ul className={styles.list}>
            {group.items.map((ev) => (
              <EventCard key={ev.id} ev={ev} />
            ))}
          </ul>
        </section>
      ))}
    </div>
  );
}
