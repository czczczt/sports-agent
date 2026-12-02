import { Segmented, type SegmentedOption } from '@/shared/ui';
import styles from './AdminRequestsView.module.css';

interface FilterProps<T extends string> {
  label: string;
  options: readonly SegmentedOption<T>[];
  value: T;
  onChange: (value: T) => void;
}

export function Filter<T extends string>({
  label,
  options,
  value,
  onChange,
}: FilterProps<T>): React.JSX.Element {
  return (
    <div className={styles.filter}>
      <span className={styles.filterLabel}>{label}</span>
      <Segmented
        className={styles.segmented}
        aria-label={label}
        options={options}
        value={value}
        onChange={onChange}
      />
    </div>
  );
}

export const toOptions = (record: Record<string, string>) =>
  Object.entries(record).map(([value, label]) => ({ value, label }));
