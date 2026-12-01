import type { LinkCandidate, LinkDecisionPayload, LinkProposal } from '@/shared/api';
import { dateRu, formatFullName, genderLabel, hms, safeHref, sportTitle } from '@/shared/lib';
import { useState } from 'react';
import styles from './AdminRequestsView.module.css';

const fieldLabels: Record<string, string> = {
  surname: 'Фамилия',
  first_name: 'Имя',
  patronymic: 'Отчество',
  birth: 'Год рождения',
  city: 'Город',
  club: 'Клуб Сбера',
};

function Breakdown({ candidate }: { candidate: LinkCandidate }) {
  const entries = Object.entries(candidate.breakdown ?? {});
  return (
    <span className="small muted">
      {entries.map(([key, value]) => `${fieldLabels[key] ?? key}: ${Math.round(value * 100)}%`).join(' · ')}
    </span>
  );
}

interface LinkProposalCardProps {
  item: LinkProposal;
  selected: boolean;
  pending: boolean;
  onSelect: (checked: boolean) => void;
  onDecide: (body: LinkDecisionPayload) => void;
}

export function LinkProposalCard({
  item,
  selected,
  pending,
  onSelect,
  onDecide,
}: LinkProposalCardProps): React.JSX.Element {
  const [otherId, setOtherId] = useState('');
  const row = item.row;
  return (
    <article className={['card card--pad', styles.card].join(' ')}>
      <div className={styles.header}>
        <label className="row">
          <input
            type="checkbox"
            checked={selected}
            disabled={pending}
            onChange={(event) => onSelect(event.target.checked)}
            aria-label={`Выбрать строку ${row.full_name_raw ?? item.id}`}
          />
          <span className={styles.name}>{formatFullName(row.full_name_raw)}</span>
        </label>
        <span className="chip chip--sm chip--pending">{sportTitle(item.sport)}</span>
      </div>
      <div className={styles.details}>
        <div>
          {row.event_title}
          {row.event_date ? `, ${dateRu(row.event_date)}` : ''}
        </div>
        <div>{row.race_name}</div>
        <div>
          Пол: {genderLabel(row.gender)} · Год рождения:{' '}
          {row.birth_date ? dateRu(row.birth_date) : (row.birth_year ?? '—')}
          {row.age != null && ` · Возраст: ${row.age}`}
        </div>
        <div>
          Город: {row.city ?? '—'} · Клуб: {row.club_raw ?? '—'}
        </div>
        <div>
          Место: {row.place ?? '—'} · Время: {row.time_s != null ? hms(row.time_s) : '—'}
        </div>
        {safeHref(row.source_url) && (
          <a
            className={styles.candidateLink}
            href={safeHref(row.source_url)}
            target="_blank"
            rel="noreferrer"
          >
            Протокол на сайте источника
          </a>
        )}
      </div>
      <div className={styles.fields}>
        {item.candidates.map((candidate, index) => (
          <div key={candidate.athlete_id} className={styles.candidates}>
            <span className="chip chip--sm chip--brand">{Math.round(candidate.score * 100)}%</span>
            <span>
              {formatFullName(candidate.display_name)}, {candidate.birth_year ?? 'год не указан'}
              {candidate.city ? `, ${candidate.city}` : ''}
            </span>
            <Breakdown candidate={candidate} />
            <button
              type="button"
              className={`btn btn--sm ${index === 0 ? 'btn--primary' : 'btn--ghost'}`}
              disabled={pending}
              onClick={() => onDecide({ action: 'confirm', athlete_id: candidate.athlete_id })}
            >
              Это он
            </button>
          </div>
        ))}
      </div>
      <div className={styles.actions}>
        <label className="field">
          <span className="small muted">ID другого спортсмена</span>
          <input
            className="input input--sm"
            inputMode="numeric"
            value={otherId}
            onChange={(event) => setOtherId(event.target.value.replace(/\D/g, ''))}
            disabled={pending}
          />
        </label>
        <button
          type="button"
          className="btn btn--sm btn--ghost"
          disabled={pending || otherId === ''}
          onClick={() => onDecide({ action: 'other', athlete_id: Number(otherId) })}
        >
          Другой спортсмен
        </button>
        <button
          type="button"
          className="btn btn--sm btn--ghost"
          disabled={pending}
          onClick={() => onDecide({ action: 'new' })}
        >
          Новый спортсмен
        </button>
        <button
          type="button"
          className={['btn btn--sm btn--ghost', styles.reject].join(' ')}
          disabled={pending}
          onClick={() => onDecide({ action: 'reject' })}
        >
          Отклонить
        </button>
      </div>
    </article>
  );
}
