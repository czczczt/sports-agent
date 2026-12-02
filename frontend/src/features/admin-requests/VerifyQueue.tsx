import type { VerifyQueueItem } from '@/shared/api';
import { paths } from '@/shared/config';
import { dateRu, fixed1, formatFullName, genderLabel, sportTitle } from '@/shared/lib';
import { useAuth } from '@/shared/session';
import { AsyncView, Button, EmptyState, Toolbar } from '@/shared/ui';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { z } from 'zod';
import { Filter, toOptions } from './Filter';
import styles from './AdminRequestsView.module.css';
import { adminApi } from './api';

const sports = { all: 'Все', run: 'Бег', ski: 'Лыжи', triathlon: 'Триатлон', trail: 'Трейл' };
type Decision = 'confirmed' | 'not_employee';

function VerifyCard({
  item,
  pending,
  decide,
}: {
  item: VerifyQueueItem;
  pending: boolean;
  decide: (status: Decision, comment: string) => void;
}) {
  const [comment, setComment] = useState('');
  const [noteOpen, setNoteOpen] = useState(false);
  const meta = [
    sportTitle(item.sport),
    genderLabel(item.gender) || null,
    `${fixed1(item.points)} балл.`,
    `стартов: ${item.starts_count}`,
    item.birth_date ? dateRu(item.birth_date) : item.birth_year,
  ]
    .filter(Boolean)
    .join(' · ');
  return (
    <article className={['card', styles.verifyRow].join(' ')}>
      <span className="chip chip--sm chip--brand">#{item.rank}</span>
      <div className={styles.verifyMain}>
        <Link className={styles.athleteLink} to={paths.athlete(item.athlete_id)} target="_blank">
          {formatFullName(item.display_name)}
        </Link>
        <div className={styles.meta}>
          {meta}
          {' · '}
          {item.linked_username
            ? `@${item.linked_username} (${item.linked_user_email || '—'})`
            : 'нет связки с учёткой'}
        </div>
      </div>
      <div className={styles.chips}>
        <span className="chip chip--sm chip--pending">Не проверен</span>
        {item.review_reason === 'club_pattern_excluded' && (
          <span className="chip chip--sm chip--error">Клуб исключён из шаблонов</span>
        )}
      </div>
      <div className={styles.actions}>
        <Button
          size="sm"
          variant="ghost"
          iconOnly
          icon="edit"
          aria-label="Примечание проверки в «Пульсе»"
          aria-expanded={noteOpen}
          onClick={() => setNoteOpen((open) => !open)}
        />
        <Button
          size="sm"
          variant="primary"
          icon="check-circle"
          disabled={pending}
          onClick={() => decide('confirmed', comment)}
        >
          Подтвердить сотрудника
        </Button>
        <Button
          size="sm"
          variant="danger"
          icon="x"
          disabled={pending}
          onClick={() => decide('not_employee', comment)}
        >
          Не сотрудник
        </Button>
      </div>
      {noteOpen && (
        <div className={styles.verifyNote}>
          <input
            className="input input--sm"
            aria-label="Примечание проверки в «Пульсе»"
            placeholder="Примечание проверки в «Пульсе»"
            value={comment}
            onChange={(e) => setComment(e.target.value)}
            disabled={pending}
          />
        </div>
      )}
    </article>
  );
}

export function VerifyQueue() {
  const { isCaptain, captainSports } = useAuth();
  const availableSports =
    isCaptain && captainSports.length > 0
      ? Object.fromEntries(Object.entries(sports).filter(([k]) => k !== 'all' && captainSports.includes(k)))
      : sports;

  const [params, setParams] = useSearchParams();
  const topN = z.coerce.number().int().min(1).max(100).catch(10).parse(params.get('top_n'));
  const fallbackSport = captainSports[0] ?? 'run';
  const rawSport = params.get('sport') || (isCaptain && captainSports.length > 0 ? fallbackSport : 'run');
  const sport =
    isCaptain && captainSports.length > 0 && !captainSports.includes(rawSport) ? fallbackSport : rawSport;

  const setFilter = (name: string, value: string) => {
    const next = new URLSearchParams(params);
    next.set(name, value);
    setParams(next);
  };
  const cache = useQueryClient();
  const query = useQuery({
    queryKey: ['moderation', 'unverified', topN, sport],
    queryFn: ({ signal }) => adminApi.verifyQueue(topN, sport === 'all' ? undefined : sport, signal),
  });
  const decision = useMutation({
    mutationFn: ({ id, status, comment }: { id: number; status: Decision; comment: string }) =>
      adminApi.decideVerification(id, { status, comment: comment.trim() || undefined }),
    onSuccess: () =>
      Promise.all([
        cache.invalidateQueries({ queryKey: ['moderation'] }),
        cache.invalidateQueries({ queryKey: ['rating'] }),
      ]),
  });
  return (
    <>
      <Toolbar className={styles.toolbar} aria-label="Фильтры">
        <Filter
          label="Топ-N (на вид × пол)"
          options={[10, 20, 50].map((n) => ({ value: String(n), label: String(n) }))}
          value={String(topN)}
          onChange={(value) => setFilter('top_n', value)}
        />
        <Filter
          label="Вид спорта"
          options={toOptions(availableSports)}
          value={sport}
          onChange={(value) => setFilter('sport', value)}
        />
      </Toolbar>
      {decision.error && (
        <p role="alert" className={styles.notice} data-error>
          {decision.error.message}
        </p>
      )}
      {decision.data && (
        <p role="status" className={styles.notice}>
          {decision.data.message}
          {decision.data.auto_blocked_user && ' (связанный пользователь заблокирован)'}
        </p>
      )}
      <AsyncView query={query}>
        {(items) =>
          items.length === 0 ? (
            <EmptyState title="Очередь проверки пуста" text="В выбранном топе нет спортсменов на проверку." />
          ) : (
            <div className={styles.list}>
              {items.map((item) => (
                <VerifyCard
                  key={`${item.athlete_id}-${item.linked_user_id ?? ''}`}
                  item={item}
                  pending={decision.isPending}
                  decide={(status, comment) => decision.mutate({ id: item.athlete_id, status, comment })}
                />
              ))}
            </div>
          )
        }
      </AsyncView>
    </>
  );
}
