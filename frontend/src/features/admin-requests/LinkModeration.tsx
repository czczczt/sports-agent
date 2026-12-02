import { useAuth } from '@/shared/session';
import { AsyncView, Button, Checkbox, EmptyState, Toolbar } from '@/shared/ui';
import { useState } from 'react';
import { Filter } from './Filter';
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

  const decide = (action: 'confirm' | 'new' | 'reject') =>
    group.mutate({ ids: selected, action }, { onSuccess: () => setSelected([]) });

  return (
    <>
      <Toolbar className={styles.toolbar} aria-label="Фильтры">
        <Filter
          label="Вид спорта"
          options={available.map(([value, label]) => ({ value, label }))}
          value={sport}
          onChange={(value) =>
            change(() => {
              setSport(value);
              setPage(0);
            })
          }
        />
      </Toolbar>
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
              <div className={styles.bulk} data-active={selected.length > 0 || undefined}>
                <Checkbox
                  checked={selected.length === items.length}
                  indeterminate={selected.length > 0 && selected.length < items.length}
                  disabled={busy}
                  onChange={() => setSelected(selected.length === items.length ? [] : items.map((i) => i.id))}
                >
                  Выбрать все
                </Checkbox>
                <span className={styles.bulkCount} aria-live="polite">
                  {selected.length > 0 ? `Выбрано: ${selected.length}` : 'Ничего не выбрано'}
                </span>
                <div className={styles.bulkActions}>
                  <Button
                    size="sm"
                    variant="primary"
                    icon="check-circle"
                    disabled={busy || selected.length === 0}
                    onClick={() => decide('confirm')}
                  >
                    Подтвердить лучших ({selected.length})
                  </Button>
                  <Button
                    size="sm"
                    icon="plus"
                    disabled={busy || selected.length === 0}
                    onClick={() => decide('new')}
                  >
                    Создать новых ({selected.length})
                  </Button>
                  <Button
                    size="sm"
                    variant="danger"
                    icon="x"
                    disabled={busy || selected.length === 0}
                    onClick={() => decide('reject')}
                  >
                    Отклонить ({selected.length})
                  </Button>
                </div>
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
              <div className={styles.pager}>
                <Button
                  size="sm"
                  variant="ghost"
                  icon="back"
                  disabled={page === 0}
                  onClick={() => change(() => setPage(page - 1))}
                >
                  Назад
                </Button>
                <Button
                  size="sm"
                  variant="ghost"
                  disabled={items.length < LINK_PAGE_SIZE}
                  onClick={() => change(() => setPage(page + 1))}
                >
                  Дальше
                </Button>
              </div>
            </>
          )
        }
      </AsyncView>
    </>
  );
}
