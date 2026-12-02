import { paths } from '@/shared/config';
import { useAuth } from '@/shared/session';
import { Button, Icon } from '@/shared/ui';
import { useState } from 'react';

export function AuthControls(): React.JSX.Element {
  const { user, openAuthModal, logout } = useAuth();

  const [logoutError, setLogoutError] = useState<string>();
  if (user) {
    return (
      <div className="user-nav">
        <div className="user-badge" title={user.username}>
          <span className="user-badge__icon">
            <Icon name="user" className="icon-sm" />
          </span>
          <span className="user-badge__name">{user.display_name}</span>
        </div>
        <Button to={paths.accountSessions} size="sm" variant="ghost" title="Активные входы в учётную запись">
          Мои сессии
        </Button>
        <Button
          size="sm"
          variant="ghost"
          onClick={() =>
            logout().catch((error: unknown) =>
              setLogoutError(error instanceof Error ? error.message : 'Ошибка выхода'),
            )
          }
          title="Выйти из учётной записи"
        >
          Выйти
        </Button>
      </div>
    );
  }

  return (
    <>
      {logoutError && <span role="alert">{logoutError}</span>}
      <Button size="sm" variant="ghost" onClick={openAuthModal}>
        Войти
      </Button>
    </>
  );
}
