import { useEffect, useState } from 'react';
import type { RatingNorm } from '@/shared/api';
import { decimal, fixed1 } from '@/shared/lib';
import { Icon } from '@/shared/ui';
import layout from './RatingFormulaView.module.css';

const distanceTitles: Record<string, string> = {
  '24h': '24 часа',
  half_marathon: 'Полумарафон',
  marathon: 'Марафон',
  '1mile': '1 миля',
  '100km': '100 км',
};

type NormPair = Partial<Record<'M' | 'F', RatingNorm>>;
const unitLabel = (unit: string) => ({ s: 'с', km: 'км' })[unit] ?? unit;

function normCell(norm?: RatingNorm) {
  if (!norm) return '—';
  return (
    <>
      {fixed1(norm.value)}&nbsp;<span className={layout.normUnit}>{unitLabel(norm.unit)}</span>
    </>
  );
}

function readableNorm(norm: RatingNorm) {
  if (norm.unit !== 's') return `${decimal(norm.value)} ${unitLabel(norm.unit)}`;
  const tenths = Math.round(norm.value * 10);
  const hours = Math.floor(tenths / 36000);
  const minutes = Math.floor(tenths / 600) % 60;
  const seconds = (tenths % 600) / 10;
  return [hours && `${hours} ч`, minutes && `${minutes} мин`, (seconds || !tenths) && `${decimal(seconds)} с`]
    .filter(Boolean)
    .join(' ');
}

function normDetail(distance: string, { M, F }: NormPair) {
  if (distance === '24h') return 'Норматив — расстояние, которое нужно пробежать за 24 часа.';
  if ([M, F].every((n) => !n || (n.unit === 's' && n.value < 60))) {
    return 'Норматив — время прохождения дистанции в секундах.';
  }
  return [M && `Мужчины — ${readableNorm(M)}`, F && `Женщины — ${readableNorm(F)}`]
    .filter(Boolean)
    .join(' · ');
}

export function RunningNormsTable({ norms }: { norms: RatingNorm[] }) {
  const [expanded, setExpanded] = useState<string | null>(null);
  useEffect(() => {
    if (!expanded) return;
    function dismiss(event: KeyboardEvent) {
      if (event.key === 'Escape') setExpanded(null);
    }
    document.addEventListener('keydown', dismiss);
    return () => document.removeEventListener('keydown', dismiss);
  }, [expanded]);

  const distances = new Map<string, NormPair>();
  for (const norm of norms) {
    if (norm.gender !== 'M' && norm.gender !== 'F') continue;
    const pair = distances.get(norm.distance_class) ?? {};
    pair[norm.gender] = norm;
    distances.set(norm.distance_class, pair);
  }

  return (
    <table className={layout.formulaSimpleTable} aria-labelledby="norms-title">
      <thead>
        <tr>
          <th scope="col">Дистанция</th>
          <th scope="col" aria-label="Мужчины">
            <span className={layout.normFullLabel}>Мужчины</span>
            <span className={layout.normShortLabel}>Муж.</span>
          </th>
          <th scope="col" aria-label="Женщины">
            <span className={layout.normFullLabel}>Женщины</span>
            <span className={layout.normShortLabel}>Жен.</span>
          </th>
        </tr>
      </thead>
      {Array.from(distances, ([distance, pair]) => {
        const open = expanded === distance;
        const detailId = `running-norm-${distance}`;
        return (
          <tbody key={distance} className={layout.normGroup} data-open={open}>
            <tr className={layout.normRow}>
              <th scope="row">
                <button
                  type="button"
                  className={layout.normToggle}
                  aria-expanded={open}
                  aria-controls={detailId}
                  onClick={() => setExpanded(open ? null : distance)}
                >
                  <Icon name="chevron" className={layout.normChevron} />
                  {distanceTitles[distance] ?? distance.replace(/(\d)m$/, '$1 м')}
                </button>
              </th>
              <td>{normCell(pair.M)}</td>
              <td>{normCell(pair.F)}</td>
            </tr>
            <tr aria-hidden={!open} id={detailId} className={layout.normDetail}>
              <td colSpan={3}>
                <div className={layout.normCollapse}>
                  <div className={layout.normClip}>
                    <p>{normDetail(distance, pair)}</p>
                  </div>
                </div>
              </td>
            </tr>
          </tbody>
        );
      })}
    </table>
  );
}
