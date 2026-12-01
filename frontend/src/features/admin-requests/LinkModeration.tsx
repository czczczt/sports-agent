import { useAuth } from '@/shared/session';
import { AsyncView, EmptyState } from '@/shared/ui';
import { useState } from 'react';
import styles from './AdminRequestsView.module.css';
import { LinkProposalCard } from './LinkProposalCard';
import { LINK_PAGE_SIZE, useLinkDecision, useLinkGroupDecision, useLinkProposals } from './useLinkModeration';

const sports = {
  all: 'Все',
  run: 'Бег',
  ski: 'Лыжи',
  biathlon: 'Биатлон',
  triathlon: 'Триатлон',
  trail: 'Трейл',
};

export function LinkModeration(): React.JSX.Element {
  const { isCaptain, captainSports } = useAuth();
  const available = Object.entries(sports).filter(
    ([value]) => !isCaptain || (value !== 'all' && captainSports.includes(value)),
  );
  const [sport, setSport] = useState<string>(available[0]?.[0] ?? 'all');
  const [page, setPage] = useState(0);
  const [selected, setSelected] = useState<number[]>([]);
  const query = useLinkProposals(sport === 'all' ? undefined : sport, page);
  const single = useLinkDecision();
  const group = useLinkGroupDecision();
  const busy = single.isPending || group.isPending;
  const error = single.error ?? group.error;

  const change = (next: () => void) => {
    setSelected([]);
    next();
  };

  return (
    <>
      <div className={styles.filterGroup} role="group" aria-label="Вид спорта">
        <span className="small muted">Вид спорта</span>
        <div className={`rating-segment ${styles.choices}`}>
          {available.map(([value, label]) => (
            <button
              type="button"
              key={value}
              aria-pressed={sport === value}
              onClick={() =>
                change(() => {
                  setSport(value);
                  setPage(0);
                })
              }
            >
              {label}
            </button>
          ))}
        </div>
      </div>
      {error && (
        <p role="alert" className={styles.notice} data-error>
          {error.message}
        </p>
      )}
      {group.data && (
        <p role="status" className={styles.notice}>
          Обработано: {group.data.applied.length}, пропущено: {group.data.skipped.length}
        </p>
      )}
      <AsyncView query={query}>
        {(items) =>
          items.length === 0 ? (
            <EmptyState
              title="Очередь привязок пуста"
              text="Спорных привязок результатов к спортсменам нет."
            />
          ) : (
            <>
              <div className={styles.actions}>
                {(['confirm', 'new', 'reject'] as const).map((action) => (
                  <button
                    key={action}
                    type="button"
                    className={`btn btn--sm ${action === 'confirm' ? 'btn--primary' : 'btn--ghost'}`}
                    disabled={busy || selected.length === 0}
                    onClick={() =>
                      group.mutate({ ids: selected, action }, { onSuccess: () => setSelected([]) })
                    }
                  >
                    {{ confirm: 'Подтвердить лучших', new: 'Создать новых', reject: 'Отклонить' }[action]} (
                    {selected.length})
                  </button>
                ))}
                <button
                  type="button"
                  className="btn btn--sm btn--ghost"
                  disabled={busy}
                  onClick={() => setSelected(selected.length === items.length ? [] : items.map((i) => i.id))}
                >
                  {selected.length === items.length ? 'Снять выделение' : 'Выбрать все'}
                </button>
              </div>
              <div className={styles.list}>
                {items.map((item) => (
                  <LinkProposalCard
                    key={item.id}
                    item={item}
                    selected={selected.includes(item.id)}
                    pending={busy}
                    onSelect={(checked) =>
                      setSelected((current) =>
                        checked ? [...current, item.id] : current.filter((id) => id !== item.id),
                      )
                    }
                    onDecide={(body) => single.mutate({ id: item.id, body })}
                  />
                ))}
              </div>
              <div className={styles.actions}>
                <button
                  type="button"
                  className="btn btn--sm btn--ghost"
                  disabled={page === 0}
                  onClick={() => change(() => setPage(page - 1))}
                >
                  Назад
                </button>
                <button
                  type="button"
                  className="btn btn--sm btn--ghost"
                  disabled={items.length < LINK_PAGE_SIZE}
                  onClick={() => change(() => setPage(page + 1))}
                >
                  Дальше
                </button>
              </div>
            </>
          )
        }
      </AsyncView>
    </>
  );
}
