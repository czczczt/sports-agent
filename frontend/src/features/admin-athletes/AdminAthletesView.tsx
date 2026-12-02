import { useDebouncedValue } from '@/shared/hooks';
import { formatFullName, dateRu } from '@/shared/lib';
import {
  AsyncView,
  Button,
  EmptyState,
  FormField,
  FormRow,
  ModeratorOnly,
  PageHeader,
  PageRange,
  SelectField,
} from '@/shared/ui';
import { useEffect, useState } from 'react';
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
  const debouncedDraft = useDebouncedValue(draft).trim();
  useEffect(() => {
    if (debouncedDraft !== queryText) patch({ query: debouncedDraft });
    // почему: реагируем только на ввод пользователя, а не на смену URL
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [debouncedDraft]);

  return (
    <div className="stack">
      <div className="admin-actions">
        <Button variant="primary" icon="plus" onClick={() => patch({ new: '1', athlete_id: '' }, true)}>
          Добавить спортсмена
        </Button>
      </div>
      {creating && <Editor athleteId={null} onClose={() => patch({ new: '' }, true)} />}
      {!creating && selectedId !== null && (
        <Editor athleteId={selectedId} onClose={() => patch({ athlete_id: '' }, true)} />
      )}
      <RosterImport />
      <form onSubmit={(e) => e.preventDefault()} role="search" aria-label="Поиск спортсменов">
        <FormRow className="form-md">
          <FormField label="Поиск по имени">
            {(field) => (
              <input {...field} className="input" value={draft} onChange={(e) => setDraft(e.target.value)} />
            )}
          </FormField>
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
        </FormRow>
      </form>
      <AsyncView query={query} loadingText="Загрузка спортсменов…">
        {({ items: athletes, total }) =>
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
                          {athlete.excluded_at && (
                            <span className="chip chip--sm chip--muted"> убран из рейтинга</span>
                          )}
                        </td>
                        <td className="right">
                          <Button
                            size="sm"
                            variant="ghost"
                            iconOnly
                            icon="edit"
                            aria-label={`Изменить ${athlete.display_name}`}
                            onClick={() => patch({ athlete_id: String(athlete.id), new: '' }, true)}
                          />
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <PageRange
                offset={filters.offset}
                count={athletes.length}
                total={total}
                pageSize={PAGE_SIZE}
                onOffset={(offset) => patch({ offset: String(offset) }, true)}
              />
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
      <PageHeader
        title="Спортсмены"
        description="Карточки спортсменов, статус сотрудника и импорт ростера."
      />
      <AthletesPanel />
    </ModeratorOnly>
  );
}
