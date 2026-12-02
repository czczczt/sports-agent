import type { ReactNode } from 'react';
import styles from './Toolbar.module.css';

interface ToolbarProps {
  children: ReactNode;
  className?: string;
  'aria-label'?: string;
}

export function Toolbar({ children, className, ...rest }: ToolbarProps): React.JSX.Element {
  return (
    <div
      role="toolbar"
      aria-label={rest['aria-label']}
      className={[styles.toolbar, className ?? ''].join(' ')}
    >
      {children}
    </div>
  );
}
