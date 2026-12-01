import type { SplitItem } from '@/shared/api';
import { TRIATHLON_SPLITS } from '@/shared/config';
import { hms } from '@/shared/lib';
import styles from './SplitsList.module.css';

interface SplitsListProps {
  splits: SplitItem[];
}

export function SplitsList({ splits }: SplitsListProps): React.JSX.Element {
  const byCode = new Map(splits.map((s) => [s.code, s.time_s]));
  return (
    <dl className={styles.splits}>
      {TRIATHLON_SPLITS.filter((s) => byCode.has(s.code)).map((s) => (
        <div key={s.code}>
          <dt>{s.label}</dt>
          <dd className="num">{hms(byCode.get(s.code))}</dd>
        </div>
      ))}
    </dl>
  );
}
