import { dateTimeRu } from '@/shared/lib';
import { useAuth } from '@/shared/session';
import { AsyncView, EmptyState } from '@/shared/ui';
import { useState } from 'react';
import { ChangePasswordForm } from './ChangePasswordForm';
import styles from './SessionsView.module.css';
import { describeAgent } from './userAgent';
import { useRevokeOthers, useRevokeSession, useSessions } from './useSessions';

type Pending = 'others' | 'all' | string | null;

function Confirm({
  label,
  confirmLabel,
  active,
  disabled,
  onAsk,
  onCancel,
  onConfirm,
}: {
  label: string;
  confirmLabel: string;
  active: boolean;
  disabled: boolean;
  onAsk: () => void;
  onCancel: () => void;
  onConfirm: () => void;
}): React.JSX.Element {
  if (!active) {
    return (
      <button type="button" className="btn btn--sm btn--danger" disabled={disabled} onClick={onAsk}>
        {label}
      </button>
    );
  }
  return (
    <span className="admin-actions">
      <button type="button" className="btn btn--sm btn--danger" disabled={disabled} onClick={onConfirm}>
        {confirmLabel}
      </button>
      <button type="button" className="btn btn--sm btn--ghost" onClick={onCancel}>
        Отмена
      </button>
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
    <>
      <div className="page-head">
        <div className="page-head__text">
          <h1 className="h1 h1-sm">Мои сессии</h1>
          <p className="lead">Устройства, с которых выполнен вход в вашу учётную запись.</p>
        </div>
      </div>
      <AsyncView query={query} loadingText="Загрузка сессий…">
        {(sessions) =>
          sessions.length === 0 ? (
            <EmptyState title="Активных сессий нет" />
          ) : (
            <ul className={styles.list} aria-label="Активные сессии">
              {sessions.map((session) => (
                <li key={session.public_id} className={`card card--pad ${styles.item}`}>
                  <div>
                    <div className={styles.device}>
                      {describeAgent(session.user_agent)}
                      {session.current && <span className="chip chip--sm chip--brand">Текущая</span>}
                    </div>
                    <div className="small muted">
                      Вход: {dateTimeRu(session.created_at)} · активность: {dateTimeRu(session.last_seen_at)}{' '}
                      · действует до {dateTimeRu(session.absolute_expires_at)}
                    </div>
                  </div>
                  {!session.current && (
                    <Confirm
                      label="Завершить"
                      confirmLabel="Подтвердить"
                      active={pending === session.public_id}
                      disabled={busy}
                      onAsk={() => setPending(session.public_id)}
                      onCancel={done}
                      onConfirm={() => revoke.mutate(session.public_id, { onSettled: done })}
                    />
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
      <div className={styles.bulk}>
        <Confirm
          label="Завершить остальные"
          confirmLabel="Подтвердить завершение остальных"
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
        <Confirm
          label="Выйти везде"
          confirmLabel="Подтвердить выход везде"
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
      <ChangePasswordForm />
    </>
  );
}
