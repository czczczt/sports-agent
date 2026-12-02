import { dateTimeRu } from '@/shared/lib';
import { useAuth } from '@/shared/session';
import { AsyncView, Button, EmptyState, Icon, PageHeader, type IconName } from '@/shared/ui';
import { useState } from 'react';
import { ChangePasswordForm } from './ChangePasswordForm';
import styles from './SessionsView.module.css';
import { describeAgent, deviceIcon } from './userAgent';
import { useRevokeOthers, useRevokeSession, useSessions } from './useSessions';

type Pending = 'others' | 'all' | string | null;

interface ConfirmProps {
  label: string;
  confirmLabel: string;
  prompt?: string;
  variant?: 'danger' | 'secondary';
  className?: string;
  icon?: IconName;
  active: boolean;
  disabled: boolean;
  onAsk: () => void;
  onCancel: () => void;
  onConfirm: () => void;
}

function Confirm({
  label,
  confirmLabel,
  prompt,
  variant = 'danger',
  className,
  icon,
  active,
  disabled,
  onAsk,
  onCancel,
  onConfirm,
}: ConfirmProps): React.JSX.Element {
  if (!active) {
    return (
      <Button
        size="sm"
        variant={variant}
        className={className}
        icon={icon}
        disabled={disabled}
        onClick={onAsk}
      >
        {label}
      </Button>
    );
  }
  return (
    <span className={styles.confirm}>
      {prompt && <span className={styles.confirmText}>{prompt}</span>}
      <Button size="sm" variant="danger" disabled={disabled} onClick={onConfirm}>
        {confirmLabel}
      </Button>
      <Button size="sm" variant="ghost" onClick={onCancel}>
        Отмена
      </Button>
    </span>
  );
}

export function SessionsView(): React.JSX.Element {
  const { logoutAll } = useAuth();
  const query = useSessions();
  const revoke = useRevokeSession();
  const revokeOthers = useRevokeOthers();
  const [pending, setPending] = useState<Pending>(null);
  const [notice, setNotice] = useState('');
  const [logoutError, setLogoutError] = useState('');
  const busy = revoke.isPending || revokeOthers.isPending;
  const error = revoke.error ?? revokeOthers.error;
  const done = () => setPending(null);

  return (
    <div className={styles.page}>
      <PageHeader
        title="Мои сессии"
        description="Устройства, с которых выполнен вход в вашу учётную запись."
      />
      <div className={styles.layout}>
        <div className={styles.column}>
          <AsyncView query={query} loadingText="Загрузка сессий…">
            {(sessions) =>
              sessions.length === 0 ? (
                <EmptyState title="Активных сессий нет" />
              ) : (
                <ul className={styles.list} aria-label="Активные сессии">
                  {[...sessions]
                    .sort((x, y) => Number(y.current) - Number(x.current))
                    .map((session) => (
                      <li
                        key={session.public_id}
                        className={`card ${styles.item} ${session.current ? styles.current : ''}`}
                      >
                        <span className={styles.icon}>
                          <Icon name={deviceIcon(session.user_agent)} />
                        </span>
                        <div className={styles.main}>
                          <div className={styles.device}>
                            {describeAgent(session.user_agent)}
                            {session.current && <span className="chip chip--sm chip--brand">Текущая</span>}
                          </div>
                          <dl className={styles.meta}>
                            <div>
                              <dt>Вход</dt>
                              <dd>{dateTimeRu(session.created_at)}</dd>
                            </div>
                            <div>
                              <dt>Активность</dt>
                              <dd>{dateTimeRu(session.last_seen_at)}</dd>
                            </div>
                            <div>
                              <dt>Действует до</dt>
                              <dd>{dateTimeRu(session.absolute_expires_at)}</dd>
                            </div>
                          </dl>
                        </div>
                        {!session.current && (
                          <div className={styles.action}>
                            <Confirm
                              label="Завершить"
                              confirmLabel="Подтвердить"
                              icon="logout"
                              variant="secondary"
                              active={pending === session.public_id}
                              disabled={busy}
                              onAsk={() => setPending(session.public_id)}
                              onCancel={done}
                              onConfirm={() => revoke.mutate(session.public_id, { onSettled: done })}
                            />
                          </div>
                        )}
                      </li>
                    ))}
                </ul>
              )
            }
          </AsyncView>
          {error && (
            <div className="admin-notice" data-error role="alert">
              {error.message}
            </div>
          )}
          {logoutError && (
            <div className="admin-notice" data-error role="alert">
              {logoutError}
            </div>
          )}
          {notice && (
            <div className="admin-notice" role="status">
              {notice}
            </div>
          )}
        </div>
        <aside className={styles.aside} aria-label="Безопасность">
          <ChangePasswordForm />
          <section className={`card card--pad ${styles.danger}`} aria-label="Опасные действия">
            <div className={styles.dangerRow}>
              <div className={styles.dangerText}>
                <div className={styles.dangerTitle}>Завершить остальные сессии</div>
                <div className={styles.dangerHint}>Текущая сессия останется активной.</div>
              </div>
              <Confirm
                label="Завершить остальные"
                confirmLabel="Подтвердить завершение остальных"
                variant="secondary"
                className={styles.othersButton}
                active={pending === 'others'}
                disabled={busy}
                onAsk={() => setPending('others')}
                onCancel={done}
                onConfirm={() =>
                  revokeOthers.mutate(undefined, {
                    onSuccess: (result) => setNotice(`Завершено сессий: ${result.revoked}`),
                    onSettled: done,
                  })
                }
              />
            </div>
            <div className={styles.dangerRow}>
              <div className={styles.dangerText}>
                <div className={styles.dangerTitle}>Выйти на всех устройствах</div>
                <div className={styles.dangerHint}>
                  Завершит все сессии, включая эту; потребуется войти заново.
                </div>
              </div>
              <Confirm
                label="Выйти везде"
                confirmLabel="Подтвердить выход везде"
                prompt="Точно выйти везде?"
                icon="logout"
                active={pending === 'all'}
                disabled={busy}
                onAsk={() => setPending('all')}
                onCancel={done}
                onConfirm={() =>
                  logoutAll().catch((e: unknown) => {
                    setLogoutError(e instanceof Error ? e.message : 'Не удалось выйти');
                    done();
                  })
                }
              />
            </div>
          </section>
        </aside>
      </div>
    </div>
  );
}
