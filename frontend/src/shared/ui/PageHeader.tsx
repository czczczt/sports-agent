import type { ReactNode } from 'react';
import styles from './PageHeader.module.css';

interface PageHeaderProps {
  title: ReactNode;
  description?: ReactNode;
  actions?: ReactNode;
  tabs?: ReactNode;
}

export function PageHeader({ title, description, actions, tabs }: PageHeaderProps): React.JSX.Element {
  return (
    <>
      {tabs && <div className={styles.tabs}>{tabs}</div>}
      <header className={styles.header}>
        <div className={styles.text}>
          <h1 className="h1">{title}</h1>
          {description && <div className={styles.description}>{description}</div>}
        </div>
        {actions && <div className={styles.actions}>{actions}</div>}
      </header>
    </>
  );
}
