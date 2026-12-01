import type { AthleteResultItem } from '@/shared/api';
import { describeBreakdown } from '@/shared/lib';
import { Disclosure, SplitsList } from '@/shared/ui';
import styles from './AthleteProfile.module.css';

interface ResultBreakdownProps {
  result: AthleteResultItem;
}

export function ResultBreakdown({ result }: ResultBreakdownProps): React.JSX.Element | null {
  const breakdown = result.rating_points != null ? result.rating_breakdown : null;
  const splits = result.splits?.length ? result.splits : null;
  if (!breakdown && !splits) return null;
  const view = breakdown ? describeBreakdown(result.sport, breakdown) : null;
  return (
    <Disclosure summary={view ? 'Как посчитано' : 'Сплиты'}>
      {view?.formula && <div className="num strong">{view.formula}</div>}
      {view && view.params.length > 0 && (
        <dl className={styles.breakdownParams}>
          {view.params.map((p) => (
            <div key={p.label}>
              <dt>{p.label}</dt>
              <dd className="num">{p.value}</dd>
            </div>
          ))}
        </dl>
      )}
      {splits && <SplitsList splits={splits} />}
    </Disclosure>
  );
}
