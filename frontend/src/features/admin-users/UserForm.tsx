import type { AdminUser } from '@/shared/api';
import { sportTitle } from '@/shared/lib';
import { Checkbox, SelectField } from '@/shared/ui';
import { useState, type FormEvent } from 'react';
import { createStatusOptions, roleOptions, statusOptions, userSports } from './options';
import { useUpdateUser } from './useAdminUsers';

type Sport = (typeof userSports)[number];

interface UserFormProps {
  user: AdminUser;
  onClose: () => void;
}

const roles = ['user', 'captain', 'admin'] as const;
const writableStatuses = ['active', 'blocked'] as const;

function pick<T extends string>(allowed: readonly T[], value: string): T | undefined {
  return allowed.find((item) => item === value);
}

export function UserForm({ user, onClose }: UserFormProps): React.JSX.Element {
  const [role, setRole] = useState(user.role);
  const [status, setStatus] = useState(user.status);
  const [displayName, setDisplayName] = useState(user.display_name ?? '');
  const [athleteId, setAthleteId] = useState(user.athlete_id == null ? '' : String(user.athlete_id));
  const [sports, setSports] = useState<Sport[]>(() =>
    userSports.filter((sport) => user.captain_sports.includes(sport)),
  );
  const [saved, setSaved] = useState(false);
  const mutation = useUpdateUser();
  const statusChoices = pick(writableStatuses, user.status)
    ? createStatusOptions
    : statusOptions.filter((o) => o.value === user.status || o.value === 'active' || o.value === 'blocked');
  const toggleSport = (sport: Sport) =>
    setSports((prev) => (prev.includes(sport) ? prev.filter((item) => item !== sport) : [...prev, sport]));

  const submit = (event: FormEvent) => {
    event.preventDefault();
    setSaved(false);
    mutation.mutate(
      {
        id: user.id,
        body: {
          role: pick(roles, role),
          status: pick(writableStatuses, status),
          display_name: displayName.trim() || null,
          athlete_id: athleteId.trim() ? Number(athleteId) : null,
          captain_sports: role === 'captain' ? sports : [],
        },
      },
      { onSuccess: () => setSaved(true) },
    );
  };

  return (
    <form className="card card--pad stack" onSubmit={submit} aria-label={`Пользователь ${user.username}`}>
      <h2 className="h2">Пользователь {user.username}</h2>
      <div className="admin-form-grid">
        <SelectField label="Роль" name="role" value={role} onChange={setRole} options={roleOptions} />
        <SelectField
          label="Статус"
          name="status"
          value={status}
          onChange={setStatus}
          options={statusChoices}
        />
        <label className="field">
          Отображаемое имя
          <input
            className="input input--sm"
            value={displayName}
            onChange={(e) => setDisplayName(e.target.value)}
          />
        </label>
        <label className="field">
          ID спортсмена
          <input
            type="number"
            min={1}
            className="input input--sm"
            value={athleteId}
            onChange={(e) => setAthleteId(e.target.value)}
          />
        </label>
      </div>
      {role === 'captain' && (
        <fieldset className="stack">
          <legend className="small muted">Виды спорта капитана</legend>
          <div className="row">
            {userSports.map((sport) => (
              <Checkbox
                key={sport}
                className="admin-check"
                checked={sports.includes(sport)}
                onChange={() => toggleSport(sport)}
              >
                {sportTitle(sport)}
              </Checkbox>
            ))}
          </div>
        </fieldset>
      )}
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
        <button type="button" className="btn btn--sm btn--ghost" onClick={onClose}>
          Закрыть
        </button>
      </div>
    </form>
  );
}
