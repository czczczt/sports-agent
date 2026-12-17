import { TRIATHLON_STARTS } from '@/shared/config';
import { integer, sportTitle } from '@/shared/lib';
import { SelectField } from '@/shared/ui';
import { useState, type FormEvent } from 'react';
import { classChoices, classPayload, KEEP } from './classes';
import { useUpdateRace } from './useAdminRaces';

const keep = { value: '', label: 'Не менять' };
const specialOptions = [keep, ...TRIATHLON_STARTS.map(({ value, label }) => ({ value, label }))];
const specialLabel = (value?: string | null) =>
  TRIATHLON_STARTS.find((s) => s.value === (value ?? 'regular'))?.label ?? value;
const flagOptions = [keep, { value: 'true', label: 'Да' }, { value: 'false', label: 'Нет' }];

interface RaceParamsFormProps {
  raceId: number;
  sports: readonly string[];
  currentSport?: string | null;
  currentSpecial?: string | null;
}

export function RaceParamsForm({
  raceId,
  sports,
  currentSport,
  currentSpecial,
}: RaceParamsFormProps): React.JSX.Element {
  const [sport, setSport] = useState('');
  const [scoringClass, setScoringClass] = useState('');
  const [override, setOverride] = useState('');
  const [elevation, setElevation] = useState('');
  const [rl, setRl] = useState('');
  const [special, setSpecial] = useState('');
  const mutation = useUpdateRace(raceId);
  const effectiveSport = sport || currentSport;
  const isTriathlon = effectiveSport === 'triathlon';
  const classOptions = classChoices(effectiveSport);
  const changeSport = (next: string) => {
    const nextSport = next || currentSport;
    const allowed = classChoices(nextSport).map((option) => option.value);
    if (!allowed.includes(scoringClass)) setScoringClass(KEEP);
    if (!allowed.includes(override)) setOverride(KEEP);
    setSport(next);
  };
  const sportOptions = [keep, ...sports.map((value) => ({ value, label: sportTitle(value) }))];

  const submit = (event: FormEvent) => {
    event.preventDefault();
    mutation.mutate({
      sport: sport || undefined,
      scoring_class: classPayload(scoringClass, effectiveSport),
      distance_class_override: classPayload(override, effectiveSport),
      elevation_gain_m: elevation.trim() ? Number(elevation) : undefined,
      is_rl_series: rl ? rl === 'true' : undefined,
      special: isTriathlon ? TRIATHLON_STARTS.find((s) => s.value === special)?.value : undefined,
    });
  };

  const saved = mutation.data;
  return (
    <form className="stack" onSubmit={submit} aria-label="Параметры дистанции">
      <h3 className="strong">Параметры дистанции</h3>
      <div className="admin-form-grid">
        <SelectField
          label="Вид спорта"
          name="race-sport"
          value={sport}
          onChange={changeSport}
          options={sportOptions}
        />
        <SelectField
          label="Класс зачёта"
          name="race-scoring-class"
          value={scoringClass}
          onChange={setScoringClass}
          options={classOptions}
        />
        <SelectField
          label="Переопределение класса дистанции"
          name="race-class-override"
          value={override}
          onChange={setOverride}
          options={classOptions}
        />
        <label className="field">
          Набор высоты, м
          <input
            type="number"
            min={0}
            step="any"
            className="input input--sm"
            value={elevation}
            onChange={(e) => setElevation(e.target.value)}
          />
        </label>
        <SelectField label="Серия RL" name="race-rl" value={rl} onChange={setRl} options={flagOptions} />
        {isTriathlon && (
          <div className="stack">
            <SelectField
              label="Статус старта"
              name="race-special"
              value={special}
              onChange={setSpecial}
              options={specialOptions}
            />
            <span className="small muted">
              Сейчас: {specialLabel(mutation.data?.special ?? currentSpecial)}
            </span>
          </div>
        )}
      </div>
      {mutation.isPending && <p role="status">Сохраняем параметры и ожидаем завершения задачи…</p>}
      {mutation.error && (
        <div className="admin-notice" data-error role="alert">
          {mutation.error.message}
        </div>
      )}
      {saved && (
        <div className="admin-notice" role="status">
          Сохранено: {sportTitle(saved.sport) || 'вид не указан'}, класс {saved.scoring_class ?? '—'}, набор{' '}
          {saved.elevation_gain_m != null ? integer(saved.elevation_gain_m) : '—'} м, серия RL:{' '}
          {saved.is_rl_series ? 'да' : 'нет'}
          {isTriathlon && `, статус старта: ${specialLabel(saved.special)}`}
        </div>
      )}
      <div className="admin-actions">
        <button type="submit" className="btn btn--sm btn--primary" disabled={mutation.isPending}>
          Сохранить параметры
        </button>
      </div>
    </form>
  );
}
