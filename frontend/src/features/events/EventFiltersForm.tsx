import { SOURCE_KEYS, sourceName } from '@/shared/lib';
import { Button, FormField, FormRow, SelectField } from '@/shared/ui';
import { zodResolver } from '@hookform/resolvers/zod';
import { useForm } from 'react-hook-form';
import { DateRangePicker } from './DateRangePicker';
import styles from './EventFiltersForm.module.css';
import type { EventFilters } from './filters';
import { eventFilters } from './filters';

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
  const { register, handleSubmit, watch, setValue } = useForm({
    defaultValues: initial,
    resolver: zodResolver(eventFilters),
  });
  const submit = handleSubmit((values) =>
    onApply({ ...values, query: values.query.trim(), city: values.city.trim() }),
  );

  return (
    <form className="card card--pad" id="events-filter-form" onSubmit={submit}>
      <FormRow className={styles.filters}>
        <FormField label="Название забега">
          {(field) => (
            <input
              className="input input--sm"
              type="text"
              {...field}
              {...register('query')}
              placeholder="Марафон, трейл..."
            />
          )}
        </FormField>
        <DateRangePicker
          from={watch('date_from')}
          to={watch('date_to')}
          onChange={(from, to) => {
            setValue('date_from', from);
            setValue('date_to', to);
          }}
        />
        <FormField label="Город">
          {(field) => (
            <input
              className="input input--sm"
              type="text"
              {...field}
              {...register('city')}
              placeholder="Москва"
            />
          )}
        </FormField>
        <SelectField
          label="Площадка"
          name="source"
          options={sourceOptions}
          value={watch('source')}
          onChange={(value) => setValue('source', value, { shouldDirty: true })}
        />
        <div className={styles.actions}>
          <Button type="submit" variant="primary">
            Применить
          </Button>
          {hasFilters && (
            <Button variant="ghost" onClick={onReset}>
              Сбросить
            </Button>
          )}
        </div>
      </FormRow>
    </form>
  );
}
