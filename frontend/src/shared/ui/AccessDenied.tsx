import { useAuth } from '@/shared/session';
import { Icon } from './Icon';

interface AccessDeniedProps {
  title: string;
  text: string;
}

export function AccessDenied({ title, text }: AccessDeniedProps): React.JSX.Element {
  const { user, openAuthModal } = useAuth();
  return (
    <div className="card empty agent-auth-guard">
      <span className="empty__icon">
        <Icon name="user" />
      </span>
      <div className="strong">{title}</div>
      <p className="small muted">{text}</p>
      {!user && (
        <button type="button" className="btn btn--primary" onClick={openAuthModal}>
          Войти
        </button>
      )}
    </div>
  );
}

export function AdminOnly({ children }: { children: React.ReactNode }): React.JSX.Element {
  const { isAdmin } = useAuth();
  if (isAdmin) return <>{children}</>;
  return (
    <AccessDenied title="Требуются права администратора" text="Этот раздел доступен только администратору." />
  );
}

export function ModeratorOnly({ children }: { children: React.ReactNode }): React.JSX.Element {
  const { isAdmin, isCaptain } = useAuth();
  if (isAdmin || isCaptain) return <>{children}</>;
  return (
    <AccessDenied title="Требуются права модератора" text="Этот раздел доступен администратору и капитану." />
  );
}
