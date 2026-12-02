import type { DynamicsPoint } from '@/shared/api';
import { CHART_FONT, useChart } from '@/shared/charts';
import { dateRu } from '@/shared/lib';
import { themeToken } from '@/shared/theme';
import type { ChartConfiguration } from 'chart.js';
import { useCallback } from 'react';
import type { PaceSeries } from './paceSeries';

const NORM_SHORT: Record<string, string> = {
  marathon: '42 км',
  half_marathon: '21.1 км',
  '10000m': '10 км',
  '5000m': '5 км',
  '3000m': '3 км',
  '1500m': '1.5 км',
  '1000m': '1 км',
  '800m': '800 м',
  '400m': '400 м',
  '200m': '200 м',
  '100m': '100 м',
  '60m': '60 м',
  '100km': '100 км',
};

export function shortDistance(d: DynamicsPoint): string {
  const short = d.norm_distance && NORM_SHORT[d.norm_distance];
  if (short) return short;
  if (d.distance_name) {
    const km = d.distance_name.match(/(\d+(?:[.,]\d+)?)\s*км/i);
    if (km?.[1]) return `${km[1].replace(',', '.')} км`;
    const m = d.distance_name.match(/(\d+)\s*м/i);
    if (m) return `${m[1]} м`;
  }
  return d.distance_name || '';
}

export function dayMonth(date: string): string {
  const parts = date ? date.split(/[-T :]/) : [];
  return parts[2] && parts[1] ? `${parts[2].padStart(2, '0')}.${parts[1].padStart(2, '0')}` : date || '';
}

interface PaceChartProps {
  series: PaceSeries;
  compact?: boolean;
}

export function PaceChart({ series, compact = false }: PaceChartProps): React.JSX.Element {
  const canvasRef = useChart(
    useCallback((): ChartConfiguration => {
      const brand = themeToken('--brand');
      const muted = themeToken('--text-muted');
      const grid = themeToken('--border-soft');
      const surface = themeToken('--surface');
      const points = series.points;
      const axisTitle = (text: string) => ({
        display: !compact,
        text,
        color: muted,
        font: { ...CHART_FONT, size: 12 },
      });
      return {
        type: 'line',
        data: {
          labels: points.map((p) => dayMonth(p.date)),
          datasets: [
            {
              label: series.axisTitle,
              data: points.map((p) => series.value(p)),
              borderColor: brand,
              backgroundColor: brand,
              pointBackgroundColor: brand,
              pointBorderColor: surface,
              pointRadius: compact ? 4 : 5,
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
          layout: { padding: { top: compact ? 8 : 0, right: 12 } },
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
              type: 'category',
              title: axisTitle('Дата старта'),
              ticks: {
                color: muted,
                font: { ...CHART_FONT, size: compact ? 10 : 11 },
                autoSkip: false,
                maxRotation: 60,
                minRotation: 0,
              },
              grid: { display: false },
            },
            y: {
              type: 'linear',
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
    }, [series, compact]),
  );

  return (
    <canvas
      ref={canvasRef}
      role="img"
      aria-label={`График: ${series.axisTitle}. Значения перечислены в таблице или списке стартов`}
    >
      {series.points.map((p) => `${p.date} · ${p.distance_name} · ${p.event_title}`).join('; ')}
    </canvas>
  );
}
