import type { AdminSettingItem } from '@/shared/api';
import { dateTimeRu } from '@/shared/lib';
import { useState, type FormEvent } from 'react';
import { useUpdateSetting } from './useAdminSettings';

const titles: Record<string, string> = {
  top_n_verify: 'Размер топа для проверки сотрудников',
  match_threshold: 'Порог сопоставления спортсменов',
  raw_ttl_days: 'Хранение сырых данных, дней',
  match_window_days: 'Окно сопоставления, дней',
  rating_period: 'Период рейтинга',
};

interface SettingRowProps {
  item: AdminSettingItem;
}

export function SettingRow({ item }: SettingRowProps): React.JSX.Element {
  const numeric = typeof item.value === 'number';
  const [value, setValue] = useState(String(item.value ?? ''));
  const [saved, setSaved] = useState(false);
  const mutation = useUpdateSetting();
  const invalid = value.trim() === '' || (numeric && Number.isNaN(Number(value)));

  const submit = (event: FormEvent) => {
    event.preventDefault();
    setSaved(false);
    mutation.mutate(
      { key: item.key, value: numeric ? Number(value) : value.trim() },
      { onSuccess: () => setSaved(true) },
    );
  };

  return (
    <form className="card card--pad stack" onSubmit={submit} aria-label={`Настройка ${item.key}`}>
      <div className="admin-form-grid">
        <label className="field">
          {titles[item.key] ?? item.key}
          <input
            className="input input--sm"
            type={numeric ? 'number' : 'text'}
            step={numeric ? 'any' : undefined}
            value={value}
            onChange={(e) => setValue(e.target.value)}
          />
        </label>
        <div className="admin-actions">
          <button type="submit" className="btn btn--sm btn--primary" disabled={mutation.isPending || invalid}>
            Сохранить
          </button>
        </div>
      </div>
      <div className="small muted">
        <code>{item.key}</code>
        {item.updated_at && ` · обновлено ${dateTimeRu(item.updated_at)}`}
      </div>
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
