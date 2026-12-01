import type { AdminSource } from '@/shared/api';
import { Checkbox } from '@/shared/ui';
import { useState, type FormEvent } from 'react';
import { useUpdateSource } from './useAdminSources';

interface SourceCardProps {
  source: AdminSource;
}

export function SourceCard({ source }: SourceCardProps): React.JSX.Element {
  const [name, setName] = useState(source.name);
  const [platform, setPlatform] = useState(source.platform ?? '');
  const [enabled, setEnabled] = useState(source.enabled);
  const [priority, setPriority] = useState(String(source.priority));
  const [baseUrl, setBaseUrl] = useState(source.base_url ?? '');
  const [sportTypes, setSportTypes] = useState(source.sport_types ?? '');
  const [saved, setSaved] = useState(false);
  const mutation = useUpdateSource();

  const submit = (event: FormEvent) => {
    event.preventDefault();
    setSaved(false);
    mutation.mutate(
      {
        id: source.id,
        body: {
          name: name.trim(),
          platform: platform.trim() || null,
          enabled,
          priority: Number(priority),
          base_url: baseUrl.trim() || null,
          sport_types: sportTypes.trim() || null,
        },
      },
      { onSuccess: () => setSaved(true) },
    );
  };

  return (
    <form className="card card--pad stack" onSubmit={submit} aria-label={`Источник ${source.name}`}>
      <div className="row row--between">
        <div>
          <h2 className="h2">{source.name}</h2>
        </div>
        <span className={enabled ? 'chip chip--sm chip--brand' : 'chip chip--sm chip--muted'}>
          {enabled ? 'Включён' : 'Выключен'}
        </span>
      </div>
      <div className="admin-form-grid">
        <label className="field">
          Название
          <input
            className="input input--sm"
            required
            value={name}
            onChange={(e) => setName(e.target.value)}
          />
        </label>
        <label className="field">
          Платформа
          <input
            className="input input--sm"
            value={platform}
            aria-describedby={`platform-hint-${source.id}`}
            onChange={(e) => setPlatform(e.target.value)}
          />
          <span id={`platform-hint-${source.id}`} className="small muted">
            Идентификатор адаптера сбора, например russiarunning. Неизвестный адаптер сервер отклонит.
          </span>
        </label>
        <label className="field">
          Базовый URL
          <input
            className="input input--sm"
            type="url"
            value={baseUrl}
            onChange={(e) => setBaseUrl(e.target.value)}
          />
        </label>
        <label className="field">
          Приоритет
          <input
            className="input input--sm"
            type="number"
            required
            value={priority}
            onChange={(e) => setPriority(e.target.value)}
          />
        </label>
        <label className="field">
          Виды спорта (через запятую)
          <input
            className="input input--sm"
            value={sportTypes}
            onChange={(e) => setSportTypes(e.target.value)}
          />
        </label>
      </div>
      <Checkbox className="admin-check" checked={enabled} onChange={(e) => setEnabled(e.target.checked)}>
        Источник включён
      </Checkbox>
      {mutation.error && (
        <div className="admin-notice" data-error role="alert">
          {mutation.error.message}
        </div>
      )}
      {saved && !mutation.error && (
        <div className="admin-notice" role="status">
          Изменения сохранены
        </div>
      )}
      <div className="admin-actions">
        <button type="submit" className="btn btn--sm btn--primary" disabled={mutation.isPending}>
          Сохранить
        </button>
      </div>
    </form>
  );
}
