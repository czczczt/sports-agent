import type { AdminSource } from '@/shared/api';
import { Button, Checkbox, FormField, FormRow } from '@/shared/ui';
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
      <FormRow className="form-md form-hinted">
        <FormField label="Название">
          {(field) => (
            <input
              {...field}
              className="input"
              required
              value={name}
              onChange={(e) => setName(e.target.value)}
            />
          )}
        </FormField>
        <FormField
          label="Платформа"
          hint="Идентификатор адаптера сбора, например russiarunning. Неизвестный адаптер сервер отклонит."
        >
          {(field) => (
            <input
              {...field}
              className="input"
              value={platform}
              onChange={(e) => setPlatform(e.target.value)}
            />
          )}
        </FormField>
        <FormField label="Базовый URL">
          {(field) => (
            <input
              {...field}
              className="input"
              type="url"
              value={baseUrl}
              onChange={(e) => setBaseUrl(e.target.value)}
            />
          )}
        </FormField>
        <FormField label="Приоритет">
          {(field) => (
            <input
              {...field}
              className="input"
              type="number"
              required
              value={priority}
              onChange={(e) => setPriority(e.target.value)}
            />
          )}
        </FormField>
        <FormField label="Виды спорта (через запятую)">
          {(field) => (
            <input
              {...field}
              className="input"
              value={sportTypes}
              onChange={(e) => setSportTypes(e.target.value)}
            />
          )}
        </FormField>
      </FormRow>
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
        <Button type="submit" variant="primary" loading={mutation.isPending}>
          Сохранить
        </Button>
      </div>
    </form>
  );
}
