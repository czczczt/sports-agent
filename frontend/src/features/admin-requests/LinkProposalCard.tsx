import type { LinkCandidate, LinkDecisionPayload, LinkProposal } from '@/shared/api';
import { Button, Checkbox } from '@/shared/ui';
import { dateRu, formatFullName, genderLabel, hms, plural, safeHref, sportTitle } from '@/shared/lib';
import { Fragment, useEffect, useRef, useState } from 'react';
import styles from './AdminRequestsView.module.css';

const fieldLabels: Record<string, string> = {
  surname: 'Фамилия',
  first_name: 'Имя',
  patronymic: 'Отчество',
  birth: 'Год',
  city: 'Город',
  club: 'Клуб',
};

const scoreTone = (score: number) =>
  score >= 0.8 ? 'chip--brand' : score >= 0.5 ? 'chip--pending' : 'chip--error';

function Breakdown({ candidate }: { candidate: LinkCandidate }) {
  const entries = Object.entries(candidate.breakdown ?? {});
  return (
    <div className={styles.breakdown}>
      {entries.map(([key, value]) => (
        <span key={key} className={`chip chip--sm ${value >= 0.8 ? 'chip--muted' : 'chip--pending'}`}>
          {`${fieldLabels[key] ?? key}: ${Math.round(value * 100)}%`}
        </span>
      ))}
    </div>
  );
}

function ScoreCaption({ candidate }: { candidate: LinkCandidate }) {
  const used = candidate.fields_used ?? Object.keys(candidate.breakdown ?? {}).length;
  if (used <= 0) return null;
  return (
    <>
      <span className={styles.scoreCaption}>{`по ${used} ${plural(used, 'полю', 'полям', 'полям')}`}</span>
      {used <= 2 && <span className={styles.scoreCaption}>Год и город не сравнивались</span>}
    </>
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
  const [otherOpen, setOtherOpen] = useState(false);
  const otherInput = useRef<HTMLInputElement>(null);
  useEffect(() => {
    if (otherOpen) otherInput.current?.focus();
  }, [otherOpen]);
  const row = item.row;
  const source = safeHref(row.source_url);
  const birth = row.birth_date ? dateRu(row.birth_date) : (row.birth_year ?? '—');
  const facts: [string, React.ReactNode][] = [
    ['Пол', genderLabel(row.gender) || '—'],
    ['Год рождения', row.age != null ? `${birth} (${row.age})` : birth],
    ['Город', row.city ?? '—'],
    ['Клуб', row.club_raw ?? '—'],
  ];
  const submitOther = () => onDecide({ action: 'other', athlete_id: Number(otherId) });

  return (
    <article
      className={['card card--pad', styles.card, styles.linkCard].join(' ')}
      data-selected={selected || undefined}
    >
      <div className={styles.header}>
        <Checkbox
          className="row"
          checked={selected}
          disabled={pending}
          onChange={(event) => onSelect(event.target.checked)}
          aria-label={`Выбрать строку ${row.full_name_raw ?? item.id}`}
        >
          <span className={styles.headerMain}>
            <span className={styles.name}>{formatFullName(row.full_name_raw)}</span>
            <span className={styles.meta}>
              {[row.event_title, row.event_date ? dateRu(row.event_date) : null, row.race_name]
                .filter(Boolean)
                .join(' · ')}
            </span>
          </span>
        </Checkbox>
        <div className={styles.chips}>
          <span className="chip chip--sm chip--pending">{sportTitle(item.sport)}</span>
          {source && (
            <Button
              size="sm"
              variant="ghost"
              iconOnly
              icon="external"
              href={source}
              target="_blank"
              rel="noreferrer"
              aria-label="Протокол на сайте источника"
            />
          )}
        </div>
      </div>
      <div className={styles.linkBody}>
        <section className={styles.pane} aria-label="Данные результата">
          <div className={styles.paneTitle}>Результат</div>
          <div className={styles.stats}>
            <div className={styles.stat}>
              <span className={styles.statLabel}>Место</span>
              <span className={styles.statValue}>{row.place ?? '—'}</span>
            </div>
            <div className={styles.stat}>
              <span className={styles.statLabel}>Время</span>
              <span className={styles.statValue}>{row.time_s != null ? hms(row.time_s) : '—'}</span>
            </div>
          </div>
          <dl className={styles.facts}>
            {facts.map(([label, value]) => (
              <Fragment key={label}>
                <dt>{label}</dt>
                <dd>{value}</dd>
              </Fragment>
            ))}
          </dl>
        </section>
        <section className={styles.pane} aria-label="Кандидаты">
          <div className={styles.paneTitle}>Кандидат</div>
          {item.candidates.length === 0 && <span className={styles.candidateMeta}>Кандидатов нет</span>}
          {item.candidates.map((candidate, index) => (
            <div key={candidate.athlete_id} className={styles.candidate}>
              <div className={styles.candidateHead}>
                <div>
                  <div className={styles.candidateName}>{formatFullName(candidate.display_name)}</div>
                  <div className={styles.candidateMeta}>
                    {[candidate.birth_year ?? 'год не указан', candidate.city].filter(Boolean).join(' · ')}
                  </div>
                </div>
                <div className={styles.scoreBox}>
                  <span className={`chip ${scoreTone(candidate.score)} ${styles.score}`}>
                    {Math.round(candidate.score * 100)}%
                  </span>
                  <ScoreCaption candidate={candidate} />
                </div>
              </div>
              <Breakdown candidate={candidate} />
              <div className={styles.actions}>
                <Button
                  size="sm"
                  variant={index === 0 ? 'primary' : 'secondary'}
                  icon="check-circle"
                  disabled={pending}
                  onClick={() => onDecide({ action: 'confirm', athlete_id: candidate.athlete_id })}
                >
                  Это он
                </Button>
              </div>
            </div>
          ))}
        </section>
      </div>
      <div className={styles.actions}>
        {otherOpen ? (
          <form
            className={styles.otherForm}
            onSubmit={(event) => {
              event.preventDefault();
              if (otherId !== '') submitOther();
            }}
          >
            <input
              className="input input--sm"
              inputMode="numeric"
              placeholder="ID спортсмена"
              aria-label="ID другого спортсмена"
              ref={otherInput}
              value={otherId}
              onChange={(event) => setOtherId(event.target.value.replace(/\D/g, ''))}
              disabled={pending}
            />
            <Button
              size="sm"
              variant="primary"
              icon="check"
              type="submit"
              disabled={pending || otherId === ''}
            >
              Подтвердить
            </Button>
            <Button
              size="sm"
              variant="ghost"
              iconOnly
              icon="x"
              aria-label="Свернуть ввод ID"
              onClick={() => setOtherOpen(false)}
            />
          </form>
        ) : (
          <Button size="sm" icon="edit" disabled={pending} onClick={() => setOtherOpen(true)}>
            Другой спортсмен
          </Button>
        )}
        <Button size="sm" icon="plus" disabled={pending} onClick={() => onDecide({ action: 'new' })}>
          Новый спортсмен
        </Button>
        <Button
          size="sm"
          variant="danger"
          icon="x"
          disabled={pending}
          onClick={() => onDecide({ action: 'reject' })}
        >
          Отклонить
        </Button>
      </div>
    </article>
  );
}
