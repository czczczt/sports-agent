import { formatFullName, dateRu } from '@/shared/lib';
import { AsyncView, EmptyState, ModeratorOnly, SelectField } from '@/shared/ui';
import { useState, type FormEvent } from 'react';
import { useSearchParams } from 'react-router-dom';
import { AthleteForm } from './AthleteForm';
import { employeeStatusOptions, hiddenOptions, PAGE_SIZE } from './options';
import { RosterImport } from './RosterImport';
import { useAdminAthlete, useAdminAthletes } from './useAdminAthletes';

const anyStatus = [{ value: '', label: 'Все статусы' }, ...employeeStatusOptions];

function Editor({ athleteId, onClose }: { athleteId: number | null; onClose: () => void }) {
  const [params, setParams] = useSearchParams();
  const detail = useAdminAthlete(athleteId);
  const onSaved = (saved: { id: number }) => {
    if (athleteId !== null) return;
    const next = new URLSearchParams(params);
    next.delete('new');
    next.set('athlete_id', String(saved.id));
    setParams(next);
  };
  if (athleteId === null) return <AthleteForm athlete={null} onClose={onClose} onSaved={onSaved} />;
  return (
    <AsyncView query={detail} loadingText="Загрузка карточки…">
      {(athlete) => <AthleteForm key={athlete.id} athlete={athlete} onClose={onClose} onSaved={onSaved} />}
    </AsyncView>
  );
}

function AthletesPanel(): React.JSX.Element {
  const [params, setParams] = useSearchParams();
  const queryText = params.get('query') ?? '';
  const [draft, setDraft] = useState(queryText);
  const filters = {
    query: queryText,
    employeeStatus: params.get('employee_status') ?? '',
    hidden: params.get('is_hidden') ?? '',
    offset: Number(params.get('offset')) || 0,
  };
  const idParam = Number(params.get('athlete_id'));
  const selectedId = Number.isInteger(idParam) && idParam > 0 ? idParam : null;
  const creating = params.get('new') === '1';
  const query = useAdminAthletes(filters);

  const patch = (changes: Record<string, string>, keepOffset = false) => {
    const next = new URLSearchParams(params);
    for (const [key, value] of Object.entries(changes)) {
      if (value) next.set(key, value);
      else next.delete(key);
    }
    if (!keepOffset) next.delete('offset');
    setParams(next);
  };
  const submit = (event: FormEvent) => {
    event.preventDefault();
    patch({ query: draft.trim() });
  };

  return (
    <div className="stack">
      <div className="admin-actions">
        <button
          type="button"
          className="btn btn--sm btn--primary"
          onClick={() => patch({ new: '1', athlete_id: '' }, true)}
        >
          Добавить спортсмена
        </button>
      </div>
      {creating && <Editor athleteId={null} onClose={() => patch({ new: '' }, true)} />}
      {!creating && selectedId !== null && (
        <Editor athleteId={selectedId} onClose={() => patch({ athlete_id: '' }, true)} />
      )}
      <RosterImport />
      <form className="admin-form-grid" onSubmit={submit} role="search" aria-label="Поиск спортсменов">
        <label className="field">
          Поиск по имени
          <input className="input input--sm" value={draft} onChange={(e) => setDraft(e.target.value)} />
        </label>
        <SelectField
          label="Статус сотрудника"
          name="filter-status"
          value={filters.employeeStatus}
          onChange={(value) => patch({ employee_status: value })}
          options={anyStatus}
        />
        <SelectField
          label="Видимость"
          name="filter-hidden"
          value={filters.hidden}
          onChange={(value) => patch({ is_hidden: value })}
          options={hiddenOptions}
        />
        <button type="submit" className="btn btn--sm btn--primary">
          Найти
        </button>
      </form>
      <AsyncView query={query} loadingText="Загрузка спортсменов…">
        {(athletes) =>
          athletes.length === 0 ? (
            <EmptyState title="Спортсменов не найдено" text="Измените запрос или фильтры." />
          ) : (
            <>
              <div className="card table-wrap">
                <table className="table">
                  <thead>
                    <tr>
                      <th>Спортсмен</th>
                      <th>Дата рождения</th>
                      <th>Клуб</th>
                      <th>Статус</th>
                      <th />
                    </tr>
                  </thead>
                  <tbody>
                    {athletes.map((athlete) => (
                      <tr key={athlete.id}>
                        <td>{formatFullName(athlete.display_name)}</td>
                        <td className="nowrap">{dateRu(athlete.birth_date)}</td>
                        <td>{athlete.club || '—'}</td>
                        <td>
                          {employeeStatusOptions.find((o) => o.value === athlete.employee_status)?.label ??
                            athlete.employee_status}
                          {athlete.is_hidden && <span className="chip chip--sm chip--muted"> скрыт</span>}
                        </td>
                        <td className="right">
                          <button
                            type="button"
                            className="btn btn--sm btn--ghost"
                            aria-label={`Изменить ${athlete.display_name}`}
                            onClick={() => patch({ athlete_id: String(athlete.id), new: '' }, true)}
                          >
                            Изменить
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <div className="admin-actions">
                <button
                  type="button"
                  className="btn btn--sm btn--ghost"
                  disabled={filters.offset === 0}
                  onClick={() => patch({ offset: String(Math.max(0, filters.offset - PAGE_SIZE)) }, true)}
                >
                  Назад
                </button>
                <button
                  type="button"
                  className="btn btn--sm btn--ghost"
                  disabled={athletes.length < PAGE_SIZE}
                  onClick={() => patch({ offset: String(filters.offset + PAGE_SIZE) }, true)}
                >
                  Вперёд
                </button>
              </div>
            </>
          )
        }
      </AsyncView>
    </div>
  );
}

export function AdminAthletesView(): React.JSX.Element {
  return (
    <ModeratorOnly>
      <div className="page-head">
        <div className="page-head__text">
          <h1 className="h1 h1-sm">Спортсмены</h1>
          <p className="lead">Карточки спортсменов, статус сотрудника и импорт ростера.</p>
        </div>
      </div>
      <AthletesPanel />
    </ModeratorOnly>
  );
}
