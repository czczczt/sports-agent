import { useId, useRef } from 'react';
import { Button, FileInput } from '@/shared/ui';
import styles from './RosterImport.module.css';
import { useImportRoster } from './useAdminAthletes';

export function RosterImport(): React.JSX.Element {
  const input = useRef<HTMLInputElement>(null);
  const hintId = useId();
  const mutation = useImportRoster();
  const result = mutation.data;

  return (
    <section className="card card--pad stack" aria-label="Импорт ростера">
      <h2 className="h2">Импорт списка сотрудников</h2>
      <p id={hintId} className="small muted">
        Файл CSV или XLSX со списком спортсменов.
      </p>
      <div className={styles.row}>
        <FileInput ref={input} label="Файл ростера" accept=".csv,.xlsx" describedBy={hintId} />
        <Button
          variant="primary"
          loading={mutation.isPending}
          onClick={() => {
            const file = input.current?.files?.[0];
            if (file) mutation.mutate(file);
          }}
        >
          Загрузить
        </Button>
      </div>
      {mutation.error && (
        <div className="admin-notice" data-error role="alert">
          {mutation.error.message}
        </div>
      )}
      {result && (
        <div className="stack" role="status">
          <div className="row">
            <span className="chip chip--sm chip--muted">Всего: {result.total}</span>
            <span className="chip chip--sm chip--brand">Создано: {result.created}</span>
            <span className="chip chip--sm chip--brand">Обновлено: {result.updated}</span>
            <span
              className={result.errors.length ? 'chip chip--sm chip--error' : 'chip chip--sm chip--muted'}
            >
              Ошибок: {result.errors.length}
            </span>
          </div>
          {result.errors.length > 0 && (
            <ul className="small">
              {result.errors.map((error) => (
                <li key={error}>{error}</li>
              ))}
            </ul>
          )}
        </div>
      )}
    </section>
  );
}
