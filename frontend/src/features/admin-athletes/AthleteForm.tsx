import type { AdminAthlete } from '@/shared/api';
import { dateRu } from '@/shared/lib';
import { useAuth } from '@/shared/session';
import { Button, Checkbox, DateInput, Modal, SelectField } from '@/shared/ui';
import { useState, type FormEvent } from 'react';
import { employeeStatusOptions, genderOptions } from './options';
import { useAthleteExclusion, useCreateAthlete, useUpdateAthlete } from './useAdminAthletes';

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
  const demoting = status === 'former' && athlete?.employee_status !== 'former';
  const { isAdmin } = useAuth();
  const { exclude, restore } = useAthleteExclusion(athlete?.id ?? 0);
  const [confirmingExclude, setConfirmingExclude] = useState(false);
  const exclusionError = exclude.error ?? restore.error;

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
        <div className="field">
          <label htmlFor="athlete-birth-date">Дата рождения</label>
          <DateInput
            id="athlete-birth-date"
            calendarLabel="Открыть календарь: дата рождения"
            value={birthDate}
            onChange={setBirthDate}
          />
        </div>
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
        <div className="field">
          <label htmlFor="athlete-since">Сотрудник с</label>
          <DateInput
            id="athlete-since"
            calendarLabel="Открыть календарь: сотрудник с"
            value={since}
            onChange={setSince}
          />
        </div>
        <div className="field">
          <label htmlFor="athlete-until">Сотрудник до</label>
          <DateInput
            id="athlete-until"
            calendarLabel="Открыть календарь: сотрудник до"
            value={until}
            onChange={setUntil}
          />
        </div>
      </div>
      <Checkbox className="admin-check" checked={hidden} onChange={(e) => setHidden(e.target.checked)}>
        Скрыть из рейтинга
      </Checkbox>
      {demoting && (
        <div className="admin-notice" data-error role="alert">
          Перевод в «бывшие» заблокирует вход связанного пользователя; спортсмен останется в рейтинге,
          действие попадёт в журнал администратора.
          <Checkbox
            className="admin-check"
            checked={confirmed}
            onChange={(e) => setConfirmed(e.target.checked)}
          >
            Подтверждаю перевод
          </Checkbox>
        </div>
      )}
      {athlete?.excluded_at && (
        <div className="admin-notice" role="status">
          Убран из рейтинга {dateRu(athlete.excluded_at)}
        </div>
      )}
      {exclusionError && (
        <div className="admin-notice" data-error role="alert">
          {exclusionError.message}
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
        {athlete && isAdmin && !athlete.excluded_at && (
          <Button size="sm" variant="ghost" onClick={() => setConfirmingExclude(true)}>
            Убрать из рейтинга
          </Button>
        )}
        {athlete && isAdmin && athlete.excluded_at && (
          <Button size="sm" variant="ghost" loading={restore.isPending} onClick={() => restore.mutate()}>
            Вернуть в рейтинг
          </Button>
        )}
      </div>
      <Modal open={confirmingExclude} onClose={() => setConfirmingExclude(false)} title="Убрать из рейтинга?">
        <p>
          {athlete?.display_name} исчезнет из рейтинга и публичных выдач. Данные и результаты сохранятся,
          спортсмена можно вернуть.
        </p>
        <div className="admin-actions">
          <Button
            variant="primary"
            loading={exclude.isPending}
            onClick={() => exclude.mutate(undefined, { onSettled: () => setConfirmingExclude(false) })}
          >
            Убрать
          </Button>
          <Button variant="ghost" onClick={() => setConfirmingExclude(false)}>
            Отмена
          </Button>
        </div>
      </Modal>
    </form>
  );
}
