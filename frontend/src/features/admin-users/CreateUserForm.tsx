import { ApiError } from '@/shared/api';
import { sportTitle } from '@/shared/lib';
import { Checkbox, SelectField } from '@/shared/ui';
import { useRef, useState, type FormEvent } from 'react';
import { createStatusOptions, roleOptions, userSports } from './options';
import { useCreateUser } from './useAdminUsers';
import { validateCreateUser } from './validation';

type Sport = (typeof userSports)[number];

const roles = ['user', 'captain', 'admin'] as const;
const statuses = ['active', 'blocked'] as const;

function pick<T extends string>(allowed: readonly T[], value: string, fallback: T): T {
  return allowed.find((item) => item === value) ?? fallback;
}

const GENERIC_ERROR = /^Ошибка \d+$/;

function RequiredLabel({ children }: { children: string }): React.JSX.Element {
  return (
    <span>
      {children}{' '}
      <span aria-hidden="true" className="field__required">
        *
      </span>
    </span>
  );
}

export function CreateUserForm({ onClose }: { onClose: () => void }): React.JSX.Element {
  const password = useRef<HTMLInputElement>(null);
  const [username, setUsername] = useState('');
  const [email, setEmail] = useState('');
  const [role, setRole] = useState('user');
  const [status, setStatus] = useState('active');
  const [displayName, setDisplayName] = useState('');
  const [city, setCity] = useState('');
  const [athleteId, setAthleteId] = useState('');
  const [sports, setSports] = useState<Sport[]>([]);
  const [problem, setProblem] = useState<string | null>(null);
  const [created, setCreated] = useState('');
  const mutation = useCreateUser();

  const toggleSport = (sport: Sport) =>
    setSports((prev) => (prev.includes(sport) ? prev.filter((item) => item !== sport) : [...prev, sport]));

  const submit = (event: FormEvent) => {
    event.preventDefault();
    setCreated('');
    const secret = password.current?.value ?? '';
    const invalid = validateCreateUser({
      username: username.trim(),
      email: email.trim(),
      password: secret,
      athleteId: athleteId.trim(),
    });
    setProblem(invalid);
    if (invalid) return;
    const name = username.trim();
    mutation.mutate(
      {
        username: name,
        email: email.trim() || null,
        password: secret,
        role: pick(roles, role, 'user'),
        status: pick(statuses, status, 'active'),
        display_name: displayName.trim() || null,
        city: city.trim() || null,
        athlete_id: athleteId.trim() ? Number(athleteId) : null,
        captain_sports: role === 'captain' ? sports : [],
      },
      {
        onSuccess: () => {
          setCreated(name);
          setUsername('');
          setEmail('');
          setDisplayName('');
          setCity('');
          setAthleteId('');
          setSports([]);
          if (password.current) password.current.value = '';
        },
      },
    );
  };

  const error = mutation.error;
  const message =
    problem ??
    (error instanceof ApiError && error.status === 409
      ? (GENERIC_ERROR.test(error.detail) ? '' : error.detail) ||
        'Пользователь с таким логином или email уже существует'
      : (error?.message ?? null));

  return (
    <form className="card card--pad stack" onSubmit={submit} aria-label="Новый пользователь" noValidate>
      <h2 className="h2">Новый пользователь</h2>
      <div className="admin-form-grid">
        <label className="field">
          <RequiredLabel>Логин</RequiredLabel>
          <input
            aria-required="true"
            className="input input--sm"
            value={username}
            onChange={(e) => setUsername(e.target.value)}
            autoComplete="off"
          />
        </label>
        <label className="field">
          Email
          <input
            className="input input--sm"
            type="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            autoComplete="off"
          />
        </label>
        <label className="field">
          <RequiredLabel>Пароль</RequiredLabel>
          <input
            ref={password}
            aria-required="true"
            className="input input--sm"
            type="password"
            autoComplete="new-password"
          />
        </label>
        <SelectField label="Роль" name="create-role" value={role} onChange={setRole} options={roleOptions} />
        <SelectField
          label="Статус"
          name="create-status"
          value={status}
          onChange={setStatus}
          options={createStatusOptions}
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
          Город
          <input className="input input--sm" value={city} onChange={(e) => setCity(e.target.value)} />
        </label>
        <label className="field">
          ID спортсмена
          <input
            className="input input--sm"
            inputMode="numeric"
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
      {message && (
        <div className="admin-notice" data-error role="alert">
          {message}
        </div>
      )}
      {created && !message && (
        <div className="admin-notice" role="status">
          Пользователь {created} создан
        </div>
      )}
      <div className="admin-actions">
        <button type="submit" className="btn btn--sm btn--primary" disabled={mutation.isPending}>
          Создать
        </button>
        <button type="button" className="btn btn--sm btn--ghost" onClick={onClose}>
          Закрыть
        </button>
      </div>
    </form>
  );
}
