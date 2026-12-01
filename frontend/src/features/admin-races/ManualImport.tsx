import { ApiError } from '@/shared/api';
import type { components } from '@/shared/api';
import { hms } from '@/shared/lib';
import { useRef, useState } from 'react';
import { useConfirmImport, usePreviewImport } from './useAdminRaces';

type Preview = components['schemas']['ManualImportPreview'];
type Result = components['schemas']['ManualImportResult'];
type Issue = components['schemas']['RowIssue'];

const FIELD_LABELS: Record<string, string> = {
  place: 'Место',
  place_gender: 'Место по полу',
  bib: 'Номер',
  full_name: 'ФИО',
  last_name: 'Фамилия',
  first_name: 'Имя',
  birth_year: 'Год рождения',
  gender: 'Пол',
  club: 'Клуб',
  city: 'Город',
  finish_time: 'Время финиша',
  status: 'Статус',
  external_participant_id: 'Внешний ID участника',
};

const DRAFT_EXPIRED = 'Черновик истёк. Выберите файл и загрузите его заново.';

function previewError(err: unknown): string {
  if (!(err instanceof ApiError)) return err instanceof Error ? err.message : 'Не удалось разобрать файл';
  if (err.status === 413) return 'Файл слишком большой: максимум 5 МБ.';
  if (err.status === 415) return 'Неподдерживаемый тип файла: нужен .csv или .xlsx.';
  if (err.status === 400) return `Файл не удалось прочитать. ${err.detail}`;
  if (err.status === 422) return `Файл пуст или сопоставление колонок некорректно. ${err.detail}`;
  return err.detail;
}

function confirmError(err: unknown): string {
  if (!(err instanceof ApiError)) return err instanceof Error ? err.message : 'Не удалось подтвердить импорт';
  if (err.status === 409) {
    return 'В забеге есть строки из других источников или старой загрузки. Админ может удалить протокол и повторить';
  }
  if (err.status === 404) return 'Черновик не найден или относится к другому забегу. Загрузите файл заново.';
  if (err.status === 422) return `Импорт отклонён: ${err.detail}`;
  return err.detail;
}

function IssueList({ title, items, total }: { title: string; items: Issue[]; total: number }) {
  if (total === 0) return null;
  return (
    <details>
      <summary>
        {title}: {total}
      </summary>
      <ul>
        {items.map((issue, index) => (
          <li key={`${issue.row}:${issue.field}:${index}`}>
            Строка {issue.row}
            {issue.field ? ` (${FIELD_LABELS[issue.field] ?? issue.field})` : ''}: {issue.message}
          </li>
        ))}
      </ul>
    </details>
  );
}

function ResultView({ result }: { result: Result }) {
  return (
    <div className="admin-notice" role="status">
      {result.replayed && <p>Этот импорт уже был выполнен ранее, повторно данные не менялись.</p>}
      <p>
        Импортировано строк: {result.imported_rows}. Удалено прежних строк: {result.removed_rows}. Привязано к
        спортсменам: {result.linked_rows}. Всего в протоколе: {result.total_count}.
      </p>
      <p>Рейтинг пересчитан: {result.rating_recalculated ? 'да' : 'нет'}</p>
    </div>
  );
}

export function ManualImport({ raceId }: { raceId: number }): React.JSX.Element {
  const input = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<Preview | null>(null);
  const [mapping, setMapping] = useState<Record<string, string>>({});
  const [result, setResult] = useState<Result | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const previewMutation = usePreviewImport(raceId);
  const confirmMutation = useConfirmImport(raceId);

  const reset = (message: string | null) => {
    setFile(null);
    setPreview(null);
    setMapping({});
    setNotice(message);
    if (input.current) input.current.value = '';
  };

  const runPreview = (next: File, nextMapping?: Record<string, string>) => {
    setNotice(null);
    setResult(null);
    confirmMutation.reset();
    previewMutation.mutate(
      { file: next, mapping: nextMapping },
      {
        onSuccess: (data) => {
          setFile(next);
          setPreview(data);
          setMapping(data.mapping);
        },
      },
    );
  };

  const confirm = () => {
    if (!preview?.draft_token) return;
    confirmMutation.mutate(preview.draft_token, {
      onSuccess: (data) => {
        setResult(data);
        reset(null);
      },
      onError: (err) => {
        if (err instanceof ApiError && err.status === 410) reset(DRAFT_EXPIRED);
      },
    });
  };

  const cleanMapping = () => Object.fromEntries(Object.entries(mapping).filter(([, field]) => field));
  const busy = previewMutation.isPending || confirmMutation.isPending;
  const confirmFailure =
    confirmMutation.error &&
    !(confirmMutation.error instanceof ApiError && confirmMutation.error.status === 410);

  return (
    <section className="stack" aria-label="Импорт протокола из файла">
      <h3 className="strong">Импорт протокола из файла</h3>
      <p className="small muted">
        Файл CSV или XLSX до 5 МБ. Загруженный протокол заменит ручные результаты дистанции.
      </p>
      <div className="admin-actions">
        <label className="field">
          Файл протокола
          <input
            ref={input}
            type="file"
            accept=".csv,.xlsx"
            className="input input--sm"
            onChange={(e) => {
              const picked = e.target.files?.[0];
              if (picked) runPreview(picked);
            }}
          />
        </label>
      </div>
      {notice && (
        <div className="admin-notice" role="status">
          {notice}
        </div>
      )}
      {previewMutation.error && (
        <div className="admin-notice" data-error role="alert">
          {previewError(previewMutation.error)}
        </div>
      )}
      {result && <ResultView result={result} />}
      {preview && file && (
        <div className="stack">
          <p>
            <strong>{preview.file_name}</strong>{' '}
            <span className="chip chip--sm chip--muted">
              {preview.mapping_source === 'auto'
                ? 'Колонки определены автоматически'
                : 'Колонки заданы вручную'}
            </span>
          </p>
          {preview.missing_required.length > 0 && (
            <div className="admin-notice" data-error role="alert">
              Не сопоставлены обязательные поля:{' '}
              {preview.missing_required.map((f) => FIELD_LABELS[f] ?? f).join(', ')}
            </div>
          )}
          <div className="card table-wrap">
            <table className="table" aria-label="Сопоставление колонок">
              <thead>
                <tr>
                  <th>Колонка файла</th>
                  <th>Поле</th>
                </tr>
              </thead>
              <tbody>
                {preview.columns.map((column) => (
                  <tr key={column}>
                    <td>{column}</td>
                    <td>
                      <select
                        className="input input--sm"
                        aria-label={`Поле для колонки ${column}`}
                        value={mapping[column] ?? ''}
                        onChange={(e) => setMapping({ ...mapping, [column]: e.target.value })}
                      >
                        <option value="">Не использовать</option>
                        {Object.entries(FIELD_LABELS).map(([value, label]) => (
                          <option key={value} value={value}>
                            {label}
                          </option>
                        ))}
                      </select>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="admin-actions">
            <button
              type="button"
              className="btn btn--sm"
              disabled={busy}
              onClick={() => runPreview(file, cleanMapping())}
            >
              Обновить предпросмотр
            </button>
          </div>
          <div className="row">
            <span className="chip chip--sm chip--muted">Строк: {preview.rows_total}</span>
            <span className="chip chip--sm chip--muted">Валидных: {preview.rows_valid}</span>
            <span className="chip chip--sm chip--brand">Привязано: {preview.linking.linked}</span>
            <span className="chip chip--sm chip--muted">Неоднозначно: {preview.linking.ambiguous}</span>
            <span className="chip chip--sm chip--muted">
              Новых спортсменов: {preview.linking.new_athletes}
            </span>
            <span className="chip chip--sm chip--muted">Без привязки: {preview.linking.unlinked}</span>
            <span className="chip chip--sm chip--muted">
              Ручных строк в забеге: {preview.existing.manual_rows}
            </span>
            <span className="chip chip--sm chip--muted">
              Чужих строк в забеге: {preview.existing.foreign_rows}
            </span>
          </div>
          {preview.preview_rows.length > 0 && (
            <div className="card table-wrap">
              <table className="table" aria-label="Предпросмотр протокола">
                <thead>
                  <tr>
                    <th>Стр.</th>
                    <th>Место</th>
                    <th>ФИО</th>
                    <th>Пол</th>
                    <th>Год</th>
                    <th>Клуб</th>
                    <th>Город</th>
                    <th>Статус</th>
                    <th>Время</th>
                  </tr>
                </thead>
                <tbody>
                  {preview.preview_rows.map((row) => (
                    <tr key={row.line}>
                      <td>{row.line}</td>
                      <td>{row.place ?? '—'}</td>
                      <td>{row.full_name}</td>
                      <td>{row.gender ?? '—'}</td>
                      <td>{row.birth_year ?? '—'}</td>
                      <td>{row.club ?? '—'}</td>
                      <td>{row.city ?? '—'}</td>
                      <td>{row.status ?? '—'}</td>
                      <td className="nowrap">{hms(row.finish_time_s)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <IssueList title="Ошибки" items={preview.errors} total={preview.errors_total} />
          <IssueList title="Предупреждения" items={preview.warnings} total={preview.warnings_total} />
          {preview.validation_error && (
            <div className="admin-notice" data-error role="alert">
              {preview.validation_error}
            </div>
          )}
          {preview.expires_at && (
            <p className="small muted">
              Черновик действует до {new Date(preview.expires_at).toLocaleString('ru-RU')}
            </p>
          )}
          {confirmFailure && (
            <div className="admin-notice" data-error role="alert">
              {confirmError(confirmMutation.error)}
            </div>
          )}
          <div className="admin-actions">
            <button
              type="button"
              className="btn btn--sm btn--primary"
              disabled={busy || !preview.can_confirm || !preview.draft_token}
              onClick={confirm}
            >
              Подтвердить импорт
            </button>
            <button type="button" className="btn btn--sm btn--ghost" onClick={() => reset(null)}>
              Отмена
            </button>
          </div>
        </div>
      )}
    </section>
  );
}
