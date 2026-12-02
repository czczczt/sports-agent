import type { AthleteResultItem } from '@/shared/api';
import { sportTitle } from '@/shared/lib';
import { Segmented } from '@/shared/ui';
import { useState } from 'react';
import styles from './AthleteProfile.module.css';
import { ResultCard } from './ResultCard';

interface AthleteResultsProps {
  results: AthleteResultItem[];
  athleteId: number;
}
const ALL = 'all';

export function AthleteResults({ results: all, athleteId }: AthleteResultsProps): React.JSX.Element {
  const [sport, setSport] = useState(ALL);
  const sports = [...new Set(all.map((r) => r.sport ?? '').filter(Boolean))];
  const active = sports.includes(sport) ? sport : ALL;
  const results = active === ALL ? all : all.filter((r) => r.sport === active);

  return (
    <section className="card">
      <div className="card__head">
        <div className="row">
          <h2 className="h2">Результаты</h2>
          <span className="chip chip--sm chip--brand">{results.length}</span>
        </div>
        {sports.length > 1 && (
          <Segmented
            aria-label="Вид спорта результатов"
            value={active}
            onChange={setSport}
            options={[
              { value: ALL, label: 'Все' },
              ...sports.map((value) => ({ value, label: sportTitle(value) })),
            ]}
          />
        )}
      </div>

      {results.length ? (
        <ul className={styles.cards}>
          {results.map((r) => (
            <ResultCard key={r.result_id} result={r} athleteId={athleteId} />
          ))}
        </ul>
      ) : (
        <div className="empty">
          <p className="small muted">Недостаточно данных.</p>
        </div>
      )}
    </section>
  );
}
