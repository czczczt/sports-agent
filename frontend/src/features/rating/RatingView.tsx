import {
  parseRatingSport,
  paths,
  RATING_SPORTS,
  SPORT_FORMULA_HINTS,
  SPORT_FORMULA_LINKS,
} from '@/shared/config';
import { useDebouncedValue } from '@/shared/hooks';
import { dateRu, parseId } from '@/shared/lib';
import { useAuth } from '@/shared/session';
import { AsyncView, DateInput, Hint, SelectField, Segmented } from '@/shared/ui';
import { useCallback, useEffect, useRef, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { z } from 'zod';
import { ageErrors, ageIsValid, parseAge } from './ageFilter';
import { RatingBoard } from './RatingBoard';
import { archiveOptions, normalizePeriod, periodCaption, presetLabel } from './periods';
import layout from './RatingView.module.css';
import { useRating, type EmployeeFilter } from './useRating';

const GENDERS = [
  { value: 'all', label: 'Все' },
  { value: 'M', label: 'Мужчины' },
  { value: 'F', label: 'Женщины' },
] as const;

const EMPLOYEE_OPTIONS = [
  { value: 'all', label: 'Все' },
  { value: 'confirmed', label: 'Подтверждённые' },
  { value: 'active', label: 'Действующие' },
  { value: 'former', label: 'Бывшие' },
] as const;

type PeriodMode = 'rolling' | 'preset' | 'custom';

const isoDate = z
  .string()
  .regex(/^\d{4}-\d{2}-\d{2}$/)
  .nullable()
  .catch(null);
const ageParam = z
  .string()
  .nullable()
  .transform((v) => (v === null ? null : parseAge(v)))
  .catch(null);

const FILTER_KEYS = ['gender', 'period', 'as_of', 'age_from', 'age_to', 'date_from', 'date_to', 'employee'];

export function RatingView(): React.JSX.Element {
  const [params, setParams] = useSearchParams();
  const { user } = useAuth();
  const isCaptainOrAdmin = user?.role === 'admin' || user?.role === 'captain';

  const sport = parseRatingSport(params.get('sport')) ?? 'run';
  const urlPeriod = normalizePeriod(sport, params.get('period'));
  const dateFromParam = isoDate.parse(params.get('date_from'));
  const dateToParam = isoDate.parse(params.get('date_to'));
  const gender = z.enum(['M', 'F']).nullable().catch(null).parse(params.get('gender'));
  const employee = z
    .enum(['all', 'confirmed', 'active', 'former'])
    .catch('all')
    .parse(params.get('employee')) as EmployeeFilter;
  const athleteId = parseId(params.get('athlete_id'));
  const ageFrom = ageParam.parse(params.get('age_from'));
  const ageTo = ageParam.parse(params.get('age_to'));

  const [customOpen, setCustomOpen] = useState(false);
  const mode: PeriodMode =
    customOpen || dateFromParam || dateToParam ? 'custom' : urlPeriod ? 'preset' : 'rolling';
  const period = mode === 'preset' ? urlPeriod : null;
  const asOf = isCaptainOrAdmin && mode === 'rolling' ? params.get('as_of') : null;
  const dateFrom = mode === 'custom' ? dateFromParam : null;
  const dateTo = mode === 'custom' ? dateToParam : null;
  const rangeOrderError = !!dateFrom && !!dateTo && dateFrom > dateTo;
  const customReady = mode !== 'custom' || (!!dateFrom && !!dateTo && !rangeOrderError);

  const [fromText, setFromText] = useState(ageFrom === null ? '' : String(ageFrom));
  const [toText, setToText] = useState(ageTo === null ? '' : String(ageTo));
  const [debouncedFrom = '', debouncedTo = ''] = useDebouncedValue(`${fromText}|${toText}`).split('|');
  const errors = ageErrors(fromText, toText);

  const query = useRating(
    { sport, asOf, gender, athleteId, ageFrom, ageTo, period, dateFrom, dateTo, employee },
    customReady,
  );
  const data = query.data;

  const patch = useCallback(
    (updates: Record<string, string | null>, replace = false) => {
      setParams(
        (prev) => {
          const next = new URLSearchParams(prev);
          for (const [key, value] of Object.entries(updates)) {
            if (value) next.set(key, value);
            else next.delete(key);
          }
          return next;
        },
        { preventScrollReset: true, replace },
      );
    },
    [setParams],
  );
  const patchRef = useRef(patch);
  patchRef.current = patch;
  const currentAge = useRef({ from: ageFrom, to: ageTo });
  currentAge.current = { from: ageFrom, to: ageTo };

  useEffect(() => {
    if (!ageIsValid(debouncedFrom, debouncedTo)) return;
    const from = parseAge(debouncedFrom);
    const to = parseAge(debouncedTo);
    if (from === currentAge.current.from && to === currentAge.current.to) return;
    patchRef.current(
      { age_from: from === null ? null : String(from), age_to: to === null ? null : String(to) },
      true,
    );
  }, [debouncedFrom, debouncedTo]);

  const hasFilters =
    FILTER_KEYS.some((key) => params.has(key)) || customOpen || fromText !== '' || toText !== '';

  const reset = () => {
    setFromText('');
    setToText('');
    setCustomOpen(false);
    patch(Object.fromEntries(FILTER_KEYS.map((key) => [key, null])));
  };

  const pickMode = (next: PeriodMode) => {
    if (next === mode) return;
    setCustomOpen(next === 'custom');
    patch({
      period: next === 'preset' ? (archiveOptions(sport)[0]?.value ?? null) : null,
      as_of: null,
      date_from: null,
      date_to: null,
    });
  };

  const sportLink = (sp: string) => {
    const q = new URLSearchParams(params);
    q.set('sport', sp);
    if (!normalizePeriod(sp, q.get('period'))) q.delete('period');
    const s = q.toString();
    return `${paths.rating}${s ? `?${s}` : ''}`;
  };

  const interval =
    data?.period_start && data.period_end ? ` ${dateRu(data.period_start)} – ${dateRu(data.period_end)}` : '';
  const caption = asOf
    ? `Срез на дату ${dateRu(asOf)}`
    : mode === 'custom'
      ? interval && `Свой период:${interval}`
      : `${periodCaption(sport, period)}${interval && ':'}${interval}`;

  return (
    <div className={layout.ratingPage}>
      <header className={layout.ratingPageHead}>
        <div className={layout.titleRow}>
          <h1 className="h1">Рейтинг</h1>
          <Link className={layout.formulaLink} to={paths.ratingFormulaFor(sport)}>
            Как считается →
          </Link>
        </div>
        <p className={layout.ratingHint}>{SPORT_FORMULA_HINTS[sport]}</p>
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
      </header>

      <section className={layout.filterBar} aria-label="Фильтры рейтинга">
        <div className={layout.filterRow}>
          <div className={layout.ratingFilter}>
            <span>Пол</span>
            <Segmented
              aria-label="Пол"
              options={GENDERS}
              value={gender ?? 'all'}
              onChange={(value) => patch({ gender: value === 'all' ? null : value })}
            />
          </div>
          <div className={layout.ratingFilter}>
            <span>Статус сотрудника</span>
            <Segmented
              aria-label="Статус сотрудника"
              options={EMPLOYEE_OPTIONS}
              value={employee}
              onChange={(value) => patch({ employee: value === 'all' ? null : value })}
            />
          </div>
          <div className={layout.ratingFilter}>
            <span id="age-label">Возраст</span>
            <div className={layout.ageGroup} role="group" aria-labelledby="age-label">
              <div className={layout.ageField}>
                <input
                  className="input"
                  inputMode="numeric"
                  aria-label="Возраст от"
                  placeholder="от"
                  value={fromText}
                  aria-invalid={!!errors.from}
                  onChange={(e) => setFromText(e.target.value)}
                />
              </div>
              <span aria-hidden="true">–</span>
              <div className={layout.ageField}>
                <input
                  className="input"
                  inputMode="numeric"
                  aria-label="Возраст до"
                  placeholder="до"
                  value={toText}
                  aria-invalid={!!errors.to}
                  onChange={(e) => setToText(e.target.value)}
                />
              </div>
            </div>
            {(errors.from || errors.to) && (
              <span className={layout.fieldError} role="alert">
                {errors.from ?? errors.to}
              </span>
            )}
          </div>
          {hasFilters && (
            <button type="button" className={`btn btn--sm btn--ghost ${layout.resetButton}`} onClick={reset}>
              Сбросить
            </button>
          )}
        </div>

        <div className={layout.filterRow}>
          <div className={layout.ratingFilter}>
            <span>Период</span>
            <Segmented
              aria-label="Период"
              options={[
                { value: 'rolling', label: 'Скользящий год' },
                { value: 'preset', label: presetLabel(sport) },
                { value: 'custom', label: 'Свой период' },
              ]}
              value={mode}
              onChange={pickMode}
            />
          </div>
          {mode === 'preset' && (
            <SelectField
              label={sport === 'ski' ? 'Сезон' : 'Год'}
              name="period"
              value={period ?? ''}
              options={archiveOptions(sport)}
              onChange={(value) => patch({ period: value })}
            />
          )}
          {mode === 'custom' && (
            <>
              <div className={layout.ratingFilter}>
                <label htmlFor="date-from-input">С даты</label>
                <DateInput
                  id="date-from-input"
                  calendarLabel="Открыть календарь начала периода"
                  value={dateFrom ?? ''}
                  onChange={(value) => patch({ date_from: value })}
                />
              </div>
              <div className={layout.ratingFilter}>
                <label htmlFor="date-to-input">По дату</label>
                <DateInput
                  id="date-to-input"
                  calendarLabel="Открыть календарь конца периода"
                  value={dateTo ?? ''}
                  onChange={(value) => patch({ date_to: value })}
                />
              </div>
            </>
          )}
          {isCaptainOrAdmin && mode === 'rolling' && (
            <div className={layout.ratingFilter}>
              <label htmlFor="as-of-input">Срез на дату</label>
              <DateInput
                id="as-of-input"
                calendarLabel="Открыть календарь среза"
                value={asOf ?? ''}
                onChange={(value) => patch({ as_of: value })}
              />
            </div>
          )}
        </div>
        {rangeOrderError ? (
          <p className={layout.fieldError} role="alert">
            Дата начала позже даты окончания
          </p>
        ) : (
          caption && <p className={layout.periodCaption}>{caption}</p>
        )}
      </section>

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
