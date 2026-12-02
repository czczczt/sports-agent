import { AsyncView, Button, EmptyState, FormField, FormRow } from '@/shared/ui';
import { useState, type FormEvent } from 'react';
import type { ClubPattern } from './api';
import styles from './AdminClubs.module.css';
import { useAddPattern, useClubPatterns, useRemovePattern } from './useAdminClubs';

const matchTitle = { substring: 'подстрока', word: 'целое слово' } as const;

function PatternGroup({ title, hint, items }: { title: string; hint: string; items: ClubPattern[] }) {
  const remove = useRemovePattern();
  return (
    <section aria-label={title} className="stack">
      <h3>{title}</h3>
      <p className="small muted">{hint}</p>
      {items.length === 0 ? (
        <p className="small muted">Паттернов нет</p>
      ) : (
        <ul className={styles.tags}>
          {items.map((item) => (
            <li key={item.id} className={`chip chip--sm ${styles.tag}`}>
              <span>
                {item.pattern} · {matchTitle[item.match]}
              </span>
              <button
                type="button"
                aria-label={`Удалить паттерн ${item.pattern}`}
                disabled={remove.isPending}
                onClick={() => remove.mutate(item.id)}
              >
                ×
              </button>
            </li>
          ))}
        </ul>
      )}
      {remove.error && (
        <div className="admin-notice" data-error role="alert">
          {remove.error.message}
        </div>
      )}
    </section>
  );
}

function AddForm() {
  const [kind, setKind] = useState<'include' | 'exclude'>('include');
  const [match, setMatch] = useState<'substring' | 'word'>('substring');
  const [pattern, setPattern] = useState('');
  const add = useAddPattern();

  const submit = (event: FormEvent) => {
    event.preventDefault();
    add.mutate({ kind, match, pattern }, { onSuccess: () => setPattern('') });
  };

  return (
    <form className="stack" onSubmit={submit} aria-label="Новый паттерн">
      <FormRow className="form-md">
        <FormField label="Тип">
          {(field) => (
            <select
              {...field}
              className="input"
              value={kind}
              onChange={(e) => setKind(e.target.value as typeof kind)}
            >
              <option value="include">Считать клубом Сбера</option>
              <option value="exclude">Стоп-лист</option>
            </select>
          )}
        </FormField>
        <FormField label="Совпадение">
          {(field) => (
            <select
              {...field}
              className="input"
              value={match}
              onChange={(e) => setMatch(e.target.value as typeof match)}
            >
              <option value="substring">Подстрока</option>
              <option value="word">Целое слово</option>
            </select>
          )}
        </FormField>
        <FormField label="Паттерн">
          {(field) => (
            <input
              {...field}
              className="input"
              required
              maxLength={100}
              value={pattern}
              onChange={(e) => setPattern(e.target.value)}
            />
          )}
        </FormField>
        <div className="form-md__action">
          <Button type="submit" variant="primary" icon="plus" disabled={add.isPending || !pattern.trim()}>
            Добавить
          </Button>
        </div>
      </FormRow>
      {add.error && (
        <div className="admin-notice" data-error role="alert">
          {add.error.message}
        </div>
      )}
    </form>
  );
}

export function ClubPatterns(): React.JSX.Element {
  const query = useClubPatterns();
  return (
    <section className={`card ${styles.panel}`} aria-labelledby="patterns-title">
      <h2 id="patterns-title" className="h2">
        Паттерны
      </h2>
      <AsyncView query={query} loadingText="Загрузка паттернов…">
        {(patterns) =>
          patterns.length === 0 ? (
            <EmptyState
              title="Паттернов нет"
              text="Детектор не найдёт ни одного клуба Сбера."
              inCard={false}
            />
          ) : (
            <div className={styles.groups}>
              <PatternGroup
                title="Клуб Сбера"
                hint="Без учёта регистра, кириллица и латиница равнозначны."
                items={patterns.filter((p) => p.kind === 'include')}
              />
              <PatternGroup
                title="Стоп-лист"
                hint="Название с таким паттерном клубом Сбера не считается."
                items={patterns.filter((p) => p.kind === 'exclude')}
              />
            </div>
          )
        }
      </AsyncView>
      <AddForm />
    </section>
  );
}
