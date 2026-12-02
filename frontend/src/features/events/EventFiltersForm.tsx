import { useDebouncedValue } from '@/shared/hooks';
import { SOURCE_KEYS, sourceName } from '@/shared/lib';
import { Button, FormField, FormRow, SelectField } from '@/shared/ui';
import { useEffect, useState } from 'react';
import { DateRangePicker } from './DateRangePicker';
import styles from './EventFiltersForm.module.css';
import type { EventFilters } from './filters';

interface EventFiltersFormProps {
  initial: EventFilters;
  hasFilters: boolean;
  onApply: (f: EventFilters) => void;
  onReset: () => void;
}

const sourceOptions = [
  { value: '', label: 'Все площадки' },
  ...SOURCE_KEYS.map((value) => ({ value, label: sourceName(value) })),
];

export function EventFiltersForm({
  initial,
  hasFilters,
  onApply,
  onReset,
}: EventFiltersFormProps): React.JSX.Element {
  const [query, setQuery] = useState(initial.query);
  const [city, setCity] = useState(initial.city);
  const [pickerKey, setPickerKey] = useState(0);
  const debouncedQuery = useDebouncedValue(query).trim();
  const debouncedCity = useDebouncedValue(city).trim();

  useEffect(() => setQuery(initial.query), [initial.query]);
  useEffect(() => setCity(initial.city), [initial.city]);

  useEffect(() => {
    if (debouncedQuery !== initial.query || debouncedCity !== initial.city) {
      onApply({ ...initial, query: debouncedQuery, city: debouncedCity });
    }
    // почему: срабатывать только на изменение debounce-значений, а не на смену URL-фильтров
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [debouncedQuery, debouncedCity]);

  return (
    <form className="card card--pad" id="events-filter-form" onSubmit={(e) => e.preventDefault()}>
      <FormRow className={styles.filters}>
        <FormField label="Название забега">
          {(field) => (
            <input
              className="input input--sm"
              type="text"
              {...field}
              name="query"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Марафон, трейл..."
            />
          )}
        </FormField>
        <DateRangePicker
          key={pickerKey}
          from={initial.date_from}
          to={initial.date_to}
          onChange={(from, to) =>
            onApply({ ...initial, query: debouncedQuery, city: debouncedCity, date_from: from, date_to: to })
          }
        />
        <FormField label="Город">
          {(field) => (
            <input
              className="input input--sm"
              type="text"
              {...field}
              name="city"
              value={city}
              onChange={(e) => setCity(e.target.value)}
              placeholder="Москва"
            />
          )}
        </FormField>
        <SelectField
          label="Площадка"
          name="source"
          options={sourceOptions}
          value={initial.source}
          onChange={(source) => onApply({ ...initial, query: debouncedQuery, city: debouncedCity, source })}
        />
        {hasFilters && (
          <div className={styles.actions}>
            <Button
              variant="ghost"
              onClick={() => {
                setQuery('');
                setCity('');
                setPickerKey((k) => k + 1);
                onReset();
              }}
            >
              Сбросить
            </Button>
          </div>
        )}
      </FormRow>
    </form>
  );
}
