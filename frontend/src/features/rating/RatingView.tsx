import {
  parseRatingSport,
  paths,
  RATING_SPORTS,
  SPORT_FORMULA_HINTS,
  SPORT_FORMULA_LINKS,
} from '@/shared/config';
import { dateRu, parseId } from '@/shared/lib';
import { useAuth } from '@/shared/session';
import { AsyncView, DateInput, Hint, SelectField, Segmented } from '@/shared/ui';
import { Link, useSearchParams } from 'react-router-dom';
import { z } from 'zod';
import { RatingBoard } from './RatingBoard';
import { AGE_GROUPS, normalizePeriod, periodOptions } from './periods';
import layout from './RatingView.module.css';
import { useRating } from './useRating';

const GENDERS = [
  { value: 'all', label: 'Все' },
  { value: 'M', label: 'Мужчины' },
  { value: 'F', label: 'Женщины' },
] as const;

const ARCHIVE_AS_OF_HINT = 'Срез на дату недоступен для архивного периода';

export function RatingView(): React.JSX.Element {
  const [params, setParams] = useSearchParams();
  const { user } = useAuth();
  const isCaptainOrAdmin = user?.role === 'admin' || user?.role === 'captain';

  const sport = parseRatingSport(params.get('sport')) ?? 'run';
  const period = normalizePeriod(sport, params.get('period'));
  const ageGroup = z.enum(AGE_GROUPS).nullable().catch(null).parse(params.get('age_group'));
  const asOf = isCaptainOrAdmin && !period ? params.get('as_of') : null;
  const gender = z.enum(['M', 'F']).nullable().catch(null).parse(params.get('gender'));
  const athleteId = parseId(params.get('athlete_id'));

  const query = useRating(sport, asOf, gender, athleteId, ageGroup, period);
  const data = query.data;

  const updateParam = (key: string, value: string | null) => {
    const next = new URLSearchParams(params);
    if (value) {
      next.set(key, value);
    } else {
      next.delete(key);
    }
    setParams(next, { preventScrollReset: true });
  };

  const sportLink = (sp: string) => {
    const q = new URLSearchParams(params);
    q.set('sport', sp);
    if (!normalizePeriod(sp, q.get('period'))) q.delete('period');
    const s = q.toString();
    return `${paths.rating}${s ? `?${s}` : ''}`;
  };

  return (
    <div className={layout.ratingPage}>
      <header className={layout.ratingPageHead}>
        <h1 className="h1">Рейтинг</h1>
        <div className={layout.ratingPageSubtitles}>
          <p>
            {period ? (
              <>Период {data ? `${dateRu(data.period_start)} — ${dateRu(data.period_end)}` : '…'}</>
            ) : asOf ? (
              <>
                Срез на дату {dateRu(asOf)} · период{' '}
                {data ? `${dateRu(data.period_start)} — ${dateRu(data.period_end)}` : '…'}
              </>
            ) : (
              <>Последние 365 дней · обновлён {data ? dateRu(data.period_end) : '…'}</>
            )}
            <Link className={layout.formulaLink} to={paths.ratingFormulaFor(sport)}>
              Как считается →
            </Link>
          </p>
          <p>{SPORT_FORMULA_HINTS[sport]}</p>
        </div>
      </header>

      <nav className={layout.ratingSports} aria-label="Виды спорта">
        {RATING_SPORTS.map((s) => (
          <Link
            key={s.id}
            className={[layout.ratingSport, sport === s.id ? layout.ratingSportActive : ''].join(' ')}
            to={sportLink(s.id)}
            preventScrollReset
          >
            {s.label}
          </Link>
        ))}
      </nav>

      <div className={layout.ratingFilters}>
        <div className={[layout.ratingFilter, layout.ratingFilterGender].join(' ')}>
          <span>Пол</span>
          <Segmented
            aria-label="Пол"
            options={GENDERS}
            value={gender ?? 'all'}
            onChange={(value) => updateParam('gender', value === 'all' ? null : value)}
          />
        </div>

        <SelectField
          label="Период"
          name="period"
          value={period ?? ''}
          options={periodOptions(sport)}
          onChange={(value) => updateParam('period', value)}
        />

        <SelectField
          label="Возрастная группа"
          name="age_group"
          value={ageGroup ?? ''}
          options={[{ value: '', label: 'Все возрасты' }, ...AGE_GROUPS.map((g) => ({ value: g, label: g }))]}
          onChange={(value) => updateParam('age_group', value)}
        />

        {isCaptainOrAdmin && (
          <div className={[layout.ratingFilter, layout.ratingFilterWide].join(' ')}>
            <label htmlFor="as-of-input">Срез на дату</label>
            <DateInput
              id="as-of-input"
              calendarLabel="Открыть календарь среза"
              value={asOf || ''}
              onChange={(value) => updateParam('as_of', value)}
              disabled={Boolean(period)}
              title={period ? ARCHIVE_AS_OF_HINT : undefined}
            />
            {(period || asOf) && (
              <div className={layout.asOfRow}>
                {period && <span className={layout.asOfHint}>{ARCHIVE_AS_OF_HINT}</span>}
                {asOf && (
                  <button
                    type="button"
                    className="btn btn--sm btn--ghost"
                    onClick={() => updateParam('as_of', null)}
                  >
                    Сбросить
                  </button>
                )}
              </div>
            )}
          </div>
        )}
      </div>

      <AsyncView query={query}>
        {(rows) => <RatingBoard data={rows} athleteId={athleteId} loading={query.isFetching} />}
      </AsyncView>

      <Hint
        label="Как считается рейтинг?"
        storageKey="rating-formula-hint"
        href={paths.ratingFormulaFor(sport)}
        linkLabel={SPORT_FORMULA_LINKS[sport]}
      >
        {SPORT_FORMULA_HINTS[sport]}
      </Hint>
    </div>
  );
}
