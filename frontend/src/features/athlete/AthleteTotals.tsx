import type { AthleteSummary, SportRatingTotal } from '@/shared/api';
import { paths, ratingSportLabel } from '@/shared/config';
import { dateRu, decimal, fixed1 } from '@/shared/lib';
import { useState } from 'react';
import { Link } from 'react-router-dom';
import styles from './AthleteProfile.module.css';

interface AthleteTotalsProps {
  athleteId: number;
  summary: AthleteSummary;
}

function pluralStarts(n: number): string {
  const mod100 = n % 100;
  const mod10 = n % 10;
  if (mod100 >= 11 && mod100 <= 14) return 'стартов';
  if (mod10 === 1) return 'старт';
  if (mod10 >= 2 && mod10 <= 4) return 'старта';
  return 'стартов';
}

function RlLine({ total }: { total: SportRatingTotal }): React.JSX.Element | null {
  if (total.rl_points == null || total.rl_contribution == null) return null;
  return (
    <>
      <span className="small muted num">Баллы за места {fixed1(total.points - total.rl_contribution)}</span>
      <span className="small muted num">
        Очки Russialoppet {decimal(total.rl_points, 1)} ÷ {total.rl_divisor} = {fixed1(total.rl_contribution)}
      </span>
    </>
  );
}

export function AthleteTotals({ athleteId, summary }: AthleteTotalsProps): React.JSX.Element {
  const totals = summary.sport_ratings ?? [];
  const [picked, setPicked] = useState<string | null>(null);
  const total = totals.find((t) => t.sport === picked) ?? totals[0];

  if (!total) {
    return (
      <section className="card card--pad card--pending">
        <div className="row row--between">
          <h2 className="h2">Место</h2>
          <span className="chip chip--sm chip--pending">нет данных</span>
        </div>
        <p className={['small', styles.period].join(' ')}>
          Недостаточно данных для рейтинга за последние 365 дней.
        </p>
      </section>
    );
  }

  return (
    <section className="card card--pad">
      <div className={['row row--between', styles.totalsHead].join(' ')}>
        <h2 className="h2">Рейтинг</h2>
        {totals.length > 1 && (
          <div className={styles.totalsTabs} role="group" aria-label="Вид спорта">
            {totals.map((t) => (
              <button
                key={t.sport}
                type="button"
                className={[
                  'chip chip--sm',
                  t.sport === total.sport ? 'chip--brand' : 'chip--muted',
                  styles.totalsTab,
                ].join(' ')}
                aria-pressed={t.sport === total.sport}
                onClick={() => setPicked(t.sport)}
              >
                {ratingSportLabel(t.sport)}
              </button>
            ))}
          </div>
        )}
        {totals.length === 1 && (
          <span className="chip chip--sm chip--brand">{ratingSportLabel(total.sport)}</span>
        )}
      </div>
      <div className={['grid-2', styles.stats].join(' ')}>
        <div>
          <Link
            to={paths.ratingFor(athleteId, total.sport)}
            className="rating-profile-link"
            title="Открыть в общем рейтинге"
          >
            <h3 className={['h2 rating-hover-target', styles.statTitle].join(' ')}>Место</h3>
            <div className="display-num num rating-hover-target rating-big-num">{total.rank}</div>
          </Link>
        </div>
        <div>
          <Link
            to={paths.ratingFormulaFor(total.sport)}
            className="points-profile-link"
            title="Как рассчитываются баллы"
          >
            <h3 className={['h2 rating-hover-target-points', styles.statTitle].join(' ')}>Баллы</h3>
            <div className="display-num num rating-hover-target-points rating-big-num">
              {fixed1(total.points)}
            </div>
          </Link>
        </div>
      </div>
      <div className={styles.totalsMeta}>
        <span
          className="small muted num"
          title={`Результаты по виду «${ratingSportLabel(total.sport)}» за 12 месяцев с баллами`}
        >
          В зачёте ({ratingSportLabel(total.sport)} · 12 мес.): {total.starts_count}{' '}
          {pluralStarts(total.starts_count)} · лучший {fixed1(total.best_points)}
        </span>
        <span className="small muted num">
          {dateRu(total.period_start)} — {dateRu(total.period_end)}
        </span>
        <RlLine total={total} />
      </div>
    </section>
  );
}
