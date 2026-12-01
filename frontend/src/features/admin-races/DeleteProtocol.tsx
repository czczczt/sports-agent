import { useState } from 'react';
import { useDeleteProtocol } from './useAdminRaces';

interface DeleteProtocolProps {
  raceId: number;
}

export function DeleteProtocol({ raceId }: DeleteProtocolProps): React.JSX.Element {
  const [confirming, setConfirming] = useState(false);
  const mutation = useDeleteProtocol(raceId);

  return (
    <section className="stack" aria-label="Удаление протокола">
      <h3 className="strong">Удаление протокола</h3>
      <p className="small muted">Все результаты дистанции будут удалены без возможности восстановления.</p>
      {mutation.error && (
        <div className="admin-notice" data-error role="alert">
          {mutation.error.message}
        </div>
      )}
      {mutation.data && (
        <div className="admin-notice" role="status">
          {mutation.data.message} Удалено строк: {mutation.data.deleted_count}
        </div>
      )}
      <div className="admin-actions">
        {confirming ? (
          <>
            <button
              type="button"
              className="btn btn--sm btn--danger"
              disabled={mutation.isPending}
              onClick={() => mutation.mutate(undefined, { onSettled: () => setConfirming(false) })}
            >
              Подтвердить удаление
            </button>
            <button type="button" className="btn btn--sm btn--ghost" onClick={() => setConfirming(false)}>
              Отмена
            </button>
          </>
        ) : (
          <button type="button" className="btn btn--sm btn--danger" onClick={() => setConfirming(true)}>
            Удалить протокол
          </button>
        )}
      </div>
    </section>
  );
}
