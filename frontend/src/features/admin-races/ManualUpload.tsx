import { hms } from '@/shared/lib';
import { useMemo, useState } from 'react';
import { parseProtocol } from './parseProtocol';
import { useManualUpload } from './useAdminRaces';

interface ManualUploadProps {
  raceId: number;
}

export function ManualUpload({ raceId }: ManualUploadProps): React.JSX.Element {
  const [text, setText] = useState('');
  const mutation = useManualUpload(raceId);
  const { rows, errors } = useMemo(() => parseProtocol(text), [text]);

  return (
    <section className="stack" aria-label="Ручная загрузка протокола">
      <h3 className="strong">Ручная загрузка протокола</h3>
      <p className="small muted">
        Одна строка на участника, поля через «;» или табуляцию: ФИО; пол (M/F); год рождения; клуб; статус
        (FIN/DNF/DSQ/DNS); место; время (ч:мм:сс). Протокол заменит текущие результаты дистанции.
      </p>
      <label className="field">
        Строки протокола
        <textarea
          className="input"
          rows={8}
          value={text}
          onChange={(e) => {
            setText(e.target.value);
            mutation.reset();
          }}
        />
      </label>
      {errors.length > 0 && (
        <ul className="admin-notice" data-error role="alert">
          {errors.map((error) => (
            <li key={error}>{error}</li>
          ))}
        </ul>
      )}
      {rows.length > 0 && (
        <div className="card table-wrap">
          <table className="table" aria-label="Предпросмотр протокола">
            <thead>
              <tr>
                <th>Место</th>
                <th>ФИО</th>
                <th>Пол</th>
                <th>Год</th>
                <th>Клуб</th>
                <th>Статус</th>
                <th>Время</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((row, index) => (
                <tr key={`${index}:${row.full_name_raw}`}>
                  <td>{row.place_abs ?? '—'}</td>
                  <td>{row.full_name_raw}</td>
                  <td>{row.gender ?? '—'}</td>
                  <td>{row.birth_year ?? '—'}</td>
                  <td>{row.club_raw ?? '—'}</td>
                  <td>{row.status}</td>
                  <td className="nowrap">{row.chip_time_s == null ? '—' : hms(row.chip_time_s)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {mutation.error && (
        <div className="admin-notice" data-error role="alert">
          {mutation.error.message}
        </div>
      )}
      {mutation.data && (
        <div className="admin-notice" role="status">
          {mutation.data.message} Загружено строк: {mutation.data.imported_count}
        </div>
      )}
      <div className="admin-actions">
        <button
          type="button"
          className="btn btn--sm btn--primary"
          disabled={mutation.isPending || rows.length === 0 || errors.length > 0}
          onClick={() => mutation.mutate(rows)}
        >
          Загрузить {rows.length > 0 ? `(${rows.length})` : ''}
        </button>
      </div>
    </section>
  );
}
