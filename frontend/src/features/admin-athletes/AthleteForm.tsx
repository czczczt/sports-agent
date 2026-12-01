import type { AdminAthlete } from '@/shared/api';
import { SelectField } from '@/shared/ui';
import { useState, type FormEvent } from 'react';
import { employeeStatusOptions, genderOptions } from './options';
import { useCreateAthlete, useUpdateAthlete } from './useAdminAthletes';

interface AthleteFormProps {
  athlete: AdminAthlete | null;
  onClose: () => void;
  onSaved: (athlete: AdminAthlete) => void;
}

const orNull = (value: string) => value.trim() || null;

export function AthleteForm({ athlete, onClose, onSaved }: AthleteFormProps): React.JSX.Element {
  const [firstName, setFirstName] = useState(athlete?.first_name ?? '');
  const [lastName, setLastName] = useState(athlete?.last_name ?? '');
  const [middleName, setMiddleName] = useState(athlete?.middle_name ?? '');
  const [birthDate, setBirthDate] = useState(athlete?.birth_date ?? '');
  const [gender, setGender] = useState(athlete?.gender ?? '');
  const [city, setCity] = useState(athlete?.city ?? '');
  const [club, setClub] = useState(athlete?.club ?? '');
  const [status, setStatus] = useState(athlete?.employee_status ?? 'presumed');
  const [since, setSince] = useState(athlete?.employee_since ?? '');
  const [until, setUntil] = useState(athlete?.employee_until ?? '');
  const [hidden, setHidden] = useState(athlete?.is_hidden ?? false);
  const [confirmed, setConfirmed] = useState(false);
  const [saved, setSaved] = useState(false);
  const create = useCreateAthlete();
  const update = useUpdateAthlete(athlete?.id ?? 0);
  const mutation = athlete ? update : create;
  const demoting = status === 'not_employee' && athlete?.employee_status !== 'not_employee';

  const submit = (event: FormEvent) => {
    event.preventDefault();
    setSaved(false);
    const fields = {
      first_name: firstName.trim(),
      last_name: lastName.trim(),
      middle_name: orNull(middleName),
      birth_date: orNull(birthDate),
      gender: orNull(gender),
      city: orNull(city),
      club: orNull(club),
      employee_status: status,
      employee_since: orNull(since),
      employee_until: orNull(until),
      is_hidden: hidden,
    };
    const options = {
      onSuccess: (result: AdminAthlete) => {
        setSaved(true);
        onSaved(result);
      },
    };
    if (athlete) update.mutate(fields, options);
    else create.mutate(fields, options);
  };

  const text = (label: string, value: string, set: (v: string) => void, required = false) => (
    <label className="field">
      {label}
      <input
        className="input input--sm"
        value={value}
        required={required}
        onChange={(e) => set(e.target.value)}
      />
    </label>
  );

  return (
    <form
      className="card card--pad stack"
      onSubmit={submit}
      aria-label={athlete ? `Спортсмен ${athlete.display_name}` : 'Новый спортсмен'}
    >
      <h2 className="h2">{athlete ? athlete.display_name : 'Новый спортсмен'}</h2>
      {athlete && (
        <div className="small muted">
          Стартов: {athlete.starts_count} · результатов: {athlete.results_count}
          {athlete.linked_username && ` · аккаунт ${athlete.linked_username}`}
        </div>
      )}
      <div className="admin-form-grid">
        {text('Фамилия', lastName, setLastName, true)}
        {text('Имя', firstName, setFirstName, true)}
        {text('Отчество', middleName, setMiddleName)}
        <label className="field">
          Дата рождения
          <input
            type="date"
            className="input input--sm"
            value={birthDate}
            onChange={(e) => setBirthDate(e.target.value)}
          />
        </label>
        <SelectField label="Пол" name="gender" value={gender} onChange={setGender} options={genderOptions} />
        {text('Город', city, setCity)}
        {text('Клуб', club, setClub)}
        <SelectField
          label="Статус сотрудника"
          name="employee_status"
          value={status}
          onChange={setStatus}
          options={employeeStatusOptions}
        />
        <label className="field">
          Сотрудник с
          <input
            type="date"
            className="input input--sm"
            value={since}
            onChange={(e) => setSince(e.target.value)}
          />
        </label>
        <label className="field">
          Сотрудник до
          <input
            type="date"
            className="input input--sm"
            value={until}
            onChange={(e) => setUntil(e.target.value)}
          />
        </label>
      </div>
      <label className="admin-check">
        <input type="checkbox" checked={hidden} onChange={(e) => setHidden(e.target.checked)} />
        Скрыть из рейтинга
      </label>
      {demoting && (
        <div className="admin-notice" data-error role="alert">
          Перевод в «не сотрудник» исключит спортсмена из рейтинга сотрудников, действие попадёт в журнал
          администратора.
          <label className="admin-check">
            <input type="checkbox" checked={confirmed} onChange={(e) => setConfirmed(e.target.checked)} />
            Подтверждаю перевод
          </label>
        </div>
      )}
      {mutation.error && (
        <div className="admin-notice" data-error role="alert">
          {mutation.error.message}
        </div>
      )}
      {saved && !mutation.error && (
        <div className="admin-notice" role="status">
          Спортсмен сохранён
        </div>
      )}
      <div className="admin-actions">
        <button
          type="submit"
          className="btn btn--sm btn--primary"
          disabled={mutation.isPending || (demoting && !confirmed)}
        >
          {athlete ? 'Сохранить' : 'Создать'}
        </button>
        <button type="button" className="btn btn--sm btn--ghost" onClick={onClose}>
          Закрыть
        </button>
      </div>
    </form>
  );
}
