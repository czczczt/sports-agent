import type { AthleteResultItem } from '@/shared/api';
import { disciplineColor, fixed1, paceMs, type DisciplineCode } from '@/shared/lib';
import styles from './ResultCard.module.css';

interface Pill {
  key: string;
  label: string;
  value: string;
  code: DisciplineCode | null;
}

function pillsOf(r: AthleteResultItem): Pill[] {
  if (r.sport === 'triathlon') {
    const d = r.discipline_pace;
    const pills: Pill[] = [];
    if (d?.swim_s_per_100m) {
      pills.push({
        key: 'swim',
        label: 'Плавание',
        value: `${paceMs(d.swim_s_per_100m)} /100 м`,
        code: 'swim',
      });
    }
    if (d?.bike_kmh) {
      pills.push({ key: 'bike', label: 'Вело', value: `${fixed1(d.bike_kmh)} км/ч`, code: 'bike' });
    }
    if (d?.run_s_per_km) {
      pills.push({ key: 'run', label: 'Бег', value: `${paceMs(d.run_s_per_km)} /км`, code: 'run' });
    }
    return pills;
  }
  const pace = r.pace_formatted;
  if (!pace || pace === '-') return [];
  return [{ key: 'pace', label: 'Темп', value: pace.replace(/^0(?=\d:)/, ''), code: null }];
}

export function PacePills({ result }: { result: AthleteResultItem }): React.JSX.Element | null {
  const pills = pillsOf(result);
  if (!pills.length) return null;
  return (
    <ul className={styles.pills} aria-label="Темп по этапам">
      {pills.map((p) => (
        <li key={p.key} className={styles.pill}>
          {p.code && (
            <span className={styles.dot} style={{ background: disciplineColor(p.code) }} aria-hidden="true" />
          )}
          <span className={styles.pillLabel}>{p.label}</span>
          <span className="num strong">{p.value}</span>
        </li>
      ))}
    </ul>
  );
}
