import { sportTitle } from '@/shared/lib';
import { SelectField } from '@/shared/ui';
import { useState, type FormEvent } from 'react';
import { useUpdateRace } from './useAdminRaces';

const keep = { value: '', label: 'Не менять' };
const specialOptions = [
  keep,
  { value: 'regular', label: 'Обычный' },
  { value: 'worlds', label: 'Чемпионат мира' },
  { value: 'kona', label: 'Кона' },
];
const flagOptions = [keep, { value: 'true', label: 'Да' }, { value: 'false', label: 'Нет' }];

interface RaceParamsFormProps {
  raceId: number;
  sports: readonly string[];
}

export function RaceParamsForm({ raceId, sports }: RaceParamsFormProps): React.JSX.Element {
  const [sport, setSport] = useState('');
  const [scoringClass, setScoringClass] = useState('');
  const [override, setOverride] = useState('');
  const [elevation, setElevation] = useState('');
  const [rl, setRl] = useState('');
  const [special, setSpecial] = useState('');
  const mutation = useUpdateRace(raceId);
  const sportOptions = [keep, ...sports.map((value) => ({ value, label: sportTitle(value) }))];

  const submit = (event: FormEvent) => {
    event.preventDefault();
    mutation.mutate({
      sport: sport || undefined,
      scoring_class: scoringClass.trim() || undefined,
      distance_class_override: override.trim() || undefined,
      elevation_gain_m: elevation.trim() ? Number(elevation) : undefined,
      is_rl_series: rl ? rl === 'true' : undefined,
      special: special || undefined,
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
          onChange={setSport}
          options={sportOptions}
        />
        <label className="field">
          Класс зачёта
          <input
            className="input input--sm"
            value={scoringClass}
            onChange={(e) => setScoringClass(e.target.value)}
          />
        </label>
        <label className="field">
          Переопределение класса дистанции
          <input className="input input--sm" value={override} onChange={(e) => setOverride(e.target.value)} />
        </label>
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
        <SelectField
          label="Особый старт"
          name="race-special"
          value={special}
          onChange={setSpecial}
          options={specialOptions}
        />
      </div>
      {mutation.error && (
        <div className="admin-notice" data-error role="alert">
          {mutation.error.message}
        </div>
      )}
      {saved && (
        <div className="admin-notice" role="status">
          Сохранено: {sportTitle(saved.sport) || 'вид не указан'}, класс {saved.scoring_class ?? '—'}, набор{' '}
          {saved.elevation_gain_m ?? '—'} м, серия RL: {saved.is_rl_series ? 'да' : 'нет'}, особый:{' '}
          {saved.special ?? 'regular'}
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
