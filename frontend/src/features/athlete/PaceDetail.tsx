import type { DynamicsPoint } from '@/shared/api';
import { dateRu } from '@/shared/lib';
import { Segmented } from '@/shared/ui';
import { useState } from 'react';
import { PaceChart } from './PaceChart';
import { buildPaceGroups } from './paceSeries';
import styles from './PaceDetail.module.css';

export function PaceDetail({ data }: { data: DynamicsPoint[] }): React.JSX.Element {
  const groups = buildPaceGroups(data);
  const [groupId, setGroupId] = useState<string>('');
  const [seriesId, setSeriesId] = useState<string>('');
  const group = groups.find((g) => g.id === groupId) ?? groups[0];
  const series = group?.series.find((s) => s.id === seriesId) ?? group?.series[0];
  if (!group || !series) return <p className="small muted">Недостаточно данных для графика.</p>;

  return (
    <div className={styles.detail}>
      <div className={styles.switches}>
        {groups.length > 1 && (
          <Segmented
            aria-label="Вид спорта графика"
            value={group.id}
            onChange={(v) => {
              setGroupId(v);
              setSeriesId('');
            }}
            options={groups.map((g) => ({ value: g.id, label: g.label }))}
          />
        )}
        {group.series.length > 1 && (
          <Segmented
            aria-label={group.id === 'tri' ? 'Дисциплина' : 'Дистанция'}
            value={series.id}
            onChange={setSeriesId}
            options={group.series.map((s) => ({ value: s.id, label: s.label }))}
          />
        )}
      </div>
      <div className={styles.chart}>
        <PaceChart series={series} />
      </div>
      <div
        className={['scroll-hint', styles.tableWrap].join(' ')}
        role="region"
        // eslint-disable-next-line jsx-a11y/no-noninteractive-tabindex -- почему: прокручиваемая область должна прокручиваться с клавиатуры
        tabIndex={0}
        aria-label={`Точки графика: ${series.label}`}
      >
        <table className={['table', styles.table].join(' ')}>
          <caption className="sr-only">Точки графика: {series.label}</caption>
          <thead>
            <tr>
              <th scope="col">Дата</th>
              <th scope="col">Старт</th>
              <th scope="col">Дистанция</th>
              <th scope="col" className="right">
                {series.valueLabel}
              </th>
            </tr>
          </thead>
          <tbody>
            {series.points.map((p, i) => {
              const v = series.value(p);
              return (
                <tr key={`${p.date}-${p.event_title}-${i}`}>
                  <td className="num nowrap">{dateRu(p.date)}</td>
                  <td>{p.event_title}</td>
                  <td className={styles.distance} title={p.distance_name}>
                    {p.distance_name}
                  </td>
                  <td className="num right nowrap">{v != null ? series.format(v) : '—'}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}
