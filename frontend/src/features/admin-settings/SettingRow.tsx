import type { AdminSettingItem } from '@/shared/api';
import { dateTimeRu } from '@/shared/lib';
import { SelectField } from '@/shared/ui';
import { useState, type FormEvent } from 'react';
import { choiceLabels, editableKey, validateNumber } from './meta';
import { useUpdateSetting } from './useAdminSettings';

const titles: Record<string, string> = {
  top_n_verify: 'Размер топа для проверки сотрудников',
  match_threshold: 'Порог автопривязки результата к спортсмену',
  match_review_threshold: 'Порог отправки привязки на модерацию',
  raw_ttl_days: 'Хранение сырых данных, дней',
  match_window_days: 'Окно сопоставления, дней',
  rating_period: 'Период рейтинга',
};

interface SettingRowProps {
  item: AdminSettingItem;
}

export function SettingRow({ item }: SettingRowProps): React.JSX.Element {
  const settingKey = editableKey(item);
  const numeric = item.value_type === 'integer' || item.value_type === 'number';
  const choices = item.choices && item.choices.length > 0 ? item.choices : null;
  const title = titles[item.key] ?? item.key;
  const [value, setValue] = useState(String(item.value ?? ''));
  const [saved, setSaved] = useState(false);
  const mutation = useUpdateSetting();
  const problem = numeric
    ? validateNumber(item, value)
    : value.trim() === ''
      ? 'Значение не может быть пустым'
      : null;

  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (!settingKey || problem) return;
    setSaved(false);
    mutation.mutate(
      { key: settingKey, value: numeric ? Number(value) : value.trim() },
      { onSuccess: () => setSaved(true) },
    );
  };

  const meta = (
    <div className="small muted">
      <code>{item.key}</code>
      {item.updated_at && ` · обновлено ${dateTimeRu(item.updated_at)}`}
    </div>
  );

  if (!settingKey) {
    return (
      <div className="card card--pad stack" role="group" aria-label={`Настройка ${item.key}`}>
        <div className="field">
          {title}
          <output className="strong">{choiceLabels[String(item.value)] ?? String(item.value ?? '—')}</output>
        </div>
        {meta}
        <div className="small muted">Только для чтения</div>
      </div>
    );
  }

  const options = choices
    ? choices.map((choice) => ({ value: choice, label: choiceLabels[choice] ?? choice }))
    : null;
  if (options && !options.some((option) => option.value === value)) {
    options.unshift({ value, label: choiceLabels[value] ?? value });
  }

  return (
    <form className="card card--pad stack" onSubmit={submit} aria-label={`Настройка ${item.key}`}>
      <div className="admin-form-grid">
        {options ? (
          <SelectField label={title} name={item.key} value={value} options={options} onChange={setValue} />
        ) : (
          <label className="field">
            {title}
            <input
              className="input input--sm"
              type={numeric ? 'number' : 'text'}
              min={numeric ? (item.minimum ?? undefined) : undefined}
              max={numeric ? (item.maximum ?? undefined) : undefined}
              step={numeric ? (item.value_type === 'integer' ? 1 : 'any') : undefined}
              value={value}
              aria-invalid={problem ? true : undefined}
              onChange={(e) => setValue(e.target.value)}
            />
          </label>
        )}
        <div className="admin-actions">
          <button
            type="submit"
            className="btn btn--sm btn--primary"
            disabled={mutation.isPending || Boolean(problem)}
          >
            Сохранить
          </button>
        </div>
      </div>
      {problem && !options && <div className="small msg-error">{problem}</div>}
      {meta}
      {mutation.error && (
        <div className="admin-notice" data-error role="alert">
          {mutation.error.message}
        </div>
      )}
      {saved && !mutation.error && (
        <div className="admin-notice" role="status">
          Настройка сохранена
        </div>
      )}
    </form>
  );
}
