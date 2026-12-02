import type { DynamicsPoint } from '@/shared/api';
import { CHART_FONT, useChart } from '@/shared/charts';
import { dateRu } from '@/shared/lib';
import { Segmented } from '@/shared/ui';
import { themeToken } from '@/shared/theme';
import type { ChartConfiguration } from 'chart.js';
import { useCallback, useState } from 'react';
import { buildPaceGroups, type PaceSeries } from './paceSeries';
import styles from './PaceDetail.module.css';

function DetailChart({ series }: { series: PaceSeries }) {
  const canvasRef = useChart(
    useCallback((): ChartConfiguration => {
      const brand = themeToken('--brand');
      const muted = themeToken('--text-muted');
      const grid = themeToken('--border-soft');
      const surface = themeToken('--surface');
      const points = series.points;
      const axisTitle = (text: string) => ({
        display: true,
        text,
        color: muted,
        font: { ...CHART_FONT, size: 12 },
      });
      return {
        type: 'line',
        data: {
          labels: points.map((p) => dateRu(p.date)),
          datasets: [
            {
              label: series.axisTitle,
              data: points.map((p) => series.value(p)),
              borderColor: brand,
              backgroundColor: brand,
              pointBackgroundColor: brand,
              pointBorderColor: surface,
              pointRadius: 5,
              pointHoverRadius: 7,
              pointHitRadius: 18,
              borderWidth: 2.5,
              tension: 0.2,
              spanGaps: true,
            },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          interaction: { mode: 'nearest', intersect: false, axis: 'x' },
          plugins: {
            legend: { display: false },
            tooltip: {
              callbacks: {
                title: (items) => {
                  const p = items[0] && points[items[0].dataIndex];
                  return p ? p.event_title : '';
                },
                label: (item) => {
                  const p = points[item.dataIndex];
                  const v = typeof item.raw === 'number' ? series.format(item.raw) : '—';
                  return p ? ` ${dateRu(p.date)} · ${v}` : '';
                },
              },
            },
          },
          scales: {
            x: {
              title: axisTitle('Дата старта'),
              ticks: { color: muted, font: CHART_FONT, maxRotation: 45, autoSkip: true },
              grid: { display: false },
            },
            y: {
              reverse: series.reverse,
              title: axisTitle(series.axisTitle),
              ticks: {
                color: muted,
                font: CHART_FONT,
                callback: (val) => (typeof val === 'number' ? series.tick(val) : val),
              },
              grid: { color: grid },
            },
          },
        },
      };
    }, [series]),
  );

  return (
    <canvas
      ref={canvasRef}
      role="img"
      aria-label={`График: ${series.axisTitle}. Точки перечислены в таблице ниже`}
    />
  );
}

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
        <DetailChart series={series} />
      </div>
      <div className={styles.tableWrap}>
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
                  <td className="nowrap">{p.distance_name}</td>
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
